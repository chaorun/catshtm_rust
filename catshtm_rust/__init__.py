from __future__ import annotations

import numpy as np
from astropy.table import Table

try:
    from . import native  # native PyO3 extension (built at install time by
    # setuptools-rust via cargo; see setup.py)
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "catshtm_rust: the native module `catshtm_rust.native` is missing.  "
        "Re-install with `pip install .` on a machine with the Rust toolchain "
        "(setuptools-rust compiles it at setup time)."
    ) from exc

__version__ = getattr(native, "CATA_VERSION", "0.1.0")

__all__ = ["cone_search", "search_htm_ind", "number_of_trixels", "xmatch_2cats"]

# NOTE: the former `catshtm_query` subprocess transport was retired when the
# packaging moved to setuptools-rust ("compile at install time, on the user's
# platform"); see commit 137bdb3 in this repository for its removal rationale.


def apply_units(table: Table, names, units) -> None:
    """ColCell 单位逐列挂上;空串/无法解析的列跳过并继续。"""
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


def table_from_structured(data: bytes, fields, itemsize: int, n: int, names, units) -> Table:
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
    apply_units(table, rec.dtype.names, units)
    return table


def table_from_matrix(data: bytes, names, units) -> Table:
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
    apply_units(table, names, units)
    return table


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
    """cone search;返回 (Table, ColCell, ColUnits),与 catsHTM 语义一致。

    永不截断:一律全量返回。"""
    kind, *rest = native.cone_search_bytes(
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
        table = table_from_structured(data, fields, itemsize, n, names, units)
        return table, list(names), list(units)
    if kind == "array2d":
        data, shape, names, units = rest
        table = table_from_matrix(data, names, units)
        return table, list(names), list(units)
    raise RuntimeError(f"unexpected payload kind {kind!r}")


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
    ids = native.search_htm_ind(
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
    return native.number_of_trixels(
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
    (缺省为当前目录),文件名与原版一致。永不截断。
    """
    if SaveResults and output_dir is None:
        output_dir = "."
    summary = native.xmatch_2cats(
        Catname1,
        Catname2,
        float(Search_radius),
        units=RadiusUnits,
        catalogs_dir=str(catalogs_dir),
        output_dir=output_dir,
        parallel=int(parallel),
    )
    return dict(summary)
