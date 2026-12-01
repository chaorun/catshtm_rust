"""catshtm_rust — catsHTM 兼容的快速星表访问与交叉匹配(Rust 内核)。

返回值约定(硬依赖 numpy 与 astropy):

- `cone_search(...)` → `(cat, ColCell, ColUnits)`:
  cat 是 **`astropy.table.Table`**(列单位已按 ColCell 挂上,
  `t.meta["colunits"]` 保留原始列表);
  复合(struct)数据集走原生 dtype 零转换通道(f8/f4/i8/i4/u1 与磁盘
  位级一致),普通数值矩阵为 (Nsrc, Ncol) float64。
- `search_htm_ind(...)` → 0-based trixel id 的 int64 ndarray。
- `number_of_trixels(...)` → int。
- `xmatch_2cats(...)` → summary dict(可选落盘 CSV,文件名与原版一致)。

差异(相对原版):RA/Dec 不支持六十进位字符串;`xmatch_2cats` 无
QueryAllFun 交互回调;`parallel` 多线程为新增能力。
**永不截断**:cone_search/xmatch 一律返回全量结果。
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess

import astropy.units as u
import numpy as np
from astropy.table import Table

try:
    from . import _native  # native PyO3 extension (fast path)
except ImportError:  # pragma: no cover - deployment without the cdylib
    _native = None
    _QUERY_BIN = os.environ.get("CATSHTM_QUERY_BIN") or shutil.which("catshtm_query")
    if _QUERY_BIN is None:
        # Neither transport is available; raise on first call with a clear
        # pointer.
        _QUERY_BIN = ""

__version__ = (
    getattr(_native, "CATA_VERSION", "0.1.0") if _native is not None else "0.1.0"
)

__all__ = ["cone_search", "search_htm_ind", "number_of_trixels", "xmatch_2cats"]


def _apply_units(table: Table, names, units) -> None:
    """挂 ColCell 单位;空串/无法解析的列跳过并继续。"""
    stored = [str(x) for x in units]
    for name, unit in zip(names, stored):
        unit = unit.strip()
        if not unit:
            continue
        try:
            table[name].unit = unit
        except Exception:
            # Non-parseable unit strings must not fail the whole table.
            pass
    table.meta["colunits"] = stored


def _table_from_structured(data: bytes, fields, itemsize: int, n: int, names, units) -> Table:
    """原生 dtype 记录字节 → 可写 structured array → Table。"""
    if len(fields) == 0 or not n:
        table = Table()
        table.meta["colunits"] = [str(x) for x in units]
        return table
    names_l, formats, offsets = zip(*fields)
    dtype = np.dtype(
        {"names": names_l, "formats": formats, "offsets": offsets, "itemsize": itemsize}
    )
    rec = np.frombuffer(data, dtype=dtype, count=n).copy()
    table = Table(rec)
    table.meta["colunits"] = [str(x) for x in units]
    _apply_units(table, rec.dtype.names, units)
    return table


def _table_from_matrix(data: bytes, names, units) -> Table:
    """(Nsrc, Ncol) float64 行主序字节 → 逐列 Table。"""
    ncol = len(names)
    flat = np.frombuffer(data, dtype="<f8")
    table = Table()
    if flat.size == 0:
        table.meta["colunits"] = [str(x) for x in units]
        return table
    mat = flat.reshape((flat.size // ncol, ncol))
    for c in range(ncol):
        table[names[c]] = mat[:, c]
    table.meta["colunits"] = [str(x) for x in units]
    _apply_units(table, names, units)
    return table


def _query_subprocess(
    CatName,
    RA,
    Dec,
    Radius,
    RadiusUnits,
    catalogs_dir,
    CatDir,
    CatBaseName,
    OnlyCone=True,
    ColRa=0,
    ColDec=1,
):
    """Native-dtype query through the statically linked `catshtm_query`
    binary (no toolchain on the host is needed; the Linux build is a
    self-contained musl ELF)."""
    if not _QUERY_BIN:
        raise RuntimeError(
            "catshtm_rust native extension is not built and the "
            "`catshtm_query` helper binary was not found (set "
            "CATSHTM_QUERY_BIN)"
        )
    cat_name = os.path.basename(os.path.normpath(CatDir if CatDir else CatName))
    cmd = [
        _QUERY_BIN,
        str(catalogs_dir),
        str(CatDir if CatDir else cat_name),
        str(CatBaseName if CatBaseName else cat_name),
        repr(float(RA)),
        repr(float(Dec)),
        repr(float(Radius)),
        str(RadiusUnits),
        "1" if OnlyCone else "0",
        str(ColRa),
        str(ColDec),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"catshtm_query failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _build_table(o):
    fields = o["fields"]
    if not fields:
        return Table()
    names_l, formats, offsets = zip(*fields)
    dtype = np.dtype(
        {"names": names_l, "formats": formats, "offsets": offsets, "itemsize": o["itemsize"]}
    )
    arr = np.frombuffer(base64.b64decode(o["data_b64"]), dtype=dtype, count=o["nrows"])
    data = arr.tobytes()
    is_matrix = all(
        t == "<f8" and off == k * 8 for k, (_, t, off) in enumerate(fields)
    )
    if is_matrix:
        return _table_from_matrix(data, [f[0] for f in fields], o["units"])
    return _table_from_structured(data, fields, o["itemsize"], o["nrows"], None, o["units"])


def cone_search(
    CatName,
    RA,
    Dec,
    Radius,
    catalogs_dir="./data",
    RadiusUnits="arcsec",
    OnlyCone=True,
    ColRa=0,
    ColDec=1,
    CatDir=None,
    CatBaseName=None,
):
    """cone search;返回 (Table, ColCell, ColUnits),与 catsHTM 语义一致。"""
    if _native is not None:
        kind, *rest = _native.cone_search_bytes(
            CatName,
            float(RA),
            float(Dec),
            float(Radius),
            units=RadiusUnits,
            catalogs_dir=str(catalogs_dir),
            cat_dir=CatDir,
            base=CatBaseName,
            only_cone=OnlyCone,
            col_ra=ColRa,
            col_dec=ColDec,
        )
        if kind == "recarray":
            data, fields, itemsize, n, names, units = rest
            return (
                _table_from_structured(data, fields, itemsize, n, names, units),
                list(names),
                list(units),
            )
        if kind == "array2d":
            data, shape, names, units = rest
            table = _table_from_matrix(data, names, units)
            return table, list(names), list(units)
        raise RuntimeError(f"unexpected payload kind {kind!r}")

    o = _query_subprocess(
        CatName, RA, Dec, Radius, RadiusUnits, catalogs_dir, CatDir, CatBaseName,
        OnlyCone, ColRa, ColDec,
    )
    table = _build_table(o)
    names = [f[0] for f in o.get("fields", [])]
    return table, list(o["names"]), list(o["units"])


def search_htm_ind(
    CatName,
    RA,
    Dec,
    Radius,
    catalogs_dir="./data",
    RadiusUnits="arcsec",
    CatDir=None,
    CatBaseName=None,
):
    """trixel-id 检索;返回 0-based int64 ndarray(与 catsHTM 口径一致)。"""
    if _native is None:
        raise NotImplementedError("search_htm_ind requires the native extension")
    ids = _native.search_htm_ind(
        CatName,
        float(RA),
        float(Dec),
        float(Radius),
        units=RadiusUnits,
        catalogs_dir=str(catalogs_dir),
        cat_dir=CatDir,
        base=CatBaseName,
    )
    return np.asarray(ids, dtype=np.int64)


def number_of_trixels(
    CatName,
    catalogs_dir="./data",
    CatDir=None,
    CatBaseName=None,
):
    """星表的 trixel 总数。"""
    if _native is None:
        raise NotImplementedError("number_of_trixels requires the native extension")
    return _native.number_of_trixels(
        CatName,
        catalogs_dir=str(catalogs_dir),
        cat_dir=CatDir,
        base=CatBaseName,
    )


def xmatch_2cats(
    Catname1,
    Catname2,
    Search_radius=2.0,
    RadiusUnits="arcsec",
    catalogs_dir="./data",
    SaveResults=False,
    output_dir=None,
    parallel=1,
):
    """双星表最近邻交叉匹配。

    返回 dict:`sources_processed` / `sources_matched` / `trixels_visited` /
    `trixels_matched`。`SaveResults=True` 时把逐行匹配写到 `output_dir`
    (缺省为当前目录),文件名与原版一致。
    """
    if _native is None:
        raise NotImplementedError("xmatch_2cats requires the native extension")
    if SaveResults and output_dir is None:
        output_dir = "."
    summary = _native.xmatch_2cats(
        Catname1,
        Catname2,
        float(Search_radius),
        units=RadiusUnits,
        catalogs_dir=str(catalogs_dir),
        output_dir=output_dir,
        parallel=int(parallel),
    )
    return dict(summary)
