# catshtm_rust

Rust-accelerated Python package for [catsHTM](https://webhome.weizmann.ac.il/home/eofek/matlab/doc/catsHTM_Content.html)
large catalogs (HDF5/HTM format): cone search, cross-matching, trixel access —
returning **`astropy.table.Table`** with units attached.

> Source of truth for the crate/algorithm/validation lives in the sibling
> workspace `catshtm-rs/` (core crate `catshtm`, HTTP server, CLI tools, tests,
> parity harnesses).  This repo holds the *installable Python package*.

## Install

The native extension is compiled **at installation time, on your platform**
(setuptools-rust drives cargo; you need the Rust toolchain and Python ≥ 3.12):

```sh
pip install .          # from this repo checkout
# or
pip install -e .       # editable
```

Hard runtime dependencies: `numpy`, `astropy`.  No prebuilt binaries exist in
this repository or on any index — the `native` module is always compiled
locally by `pip`.

## Use

```python
import catshtm_rust as cr

t, names, units = cr.cone_search(
    "GAIADR3GSPC", 5.4978, 0.6211, 900,        # RA/Dec radians, radius arcsec
    catalogs_dir="/data/nas/Catalogues/catsHTM",
)
t["ra"].unit          # 'rad' — ColCell units attached per column
t["teff"].unit        # 'K'
t.meta["colunits"]    # original unit strings
t["ra", "dec"].write("cat.ecsv")
```

- `cone_search` returns `(Table, ColCell, ColUnits)` and **never truncates**
- `search_htm_ind` → 0-based trixel ids (`np.int64`)
- `number_of_trixels` → int
- `xmatch_2cats` → summary dict; `SaveResults=True` writes the
  original-named CSV outputs
- `CatDir` / `CatBaseName` explicitly support on-disk layouts whose
  directory name differs from the file prefix
- Transport: the native module only (in-process, GIL released during heavy
  queries).  Data hosts without Python consumption use the separate
  `catshtm_query` CLI / `catshtm_server` HTTP service from `catshtm-rs`.

## Parity

Every release is validated bit-for-bit against the catsHTM Python fork
(`tools/py_parity.py` in the workspace) and, for large radii, against the
Python reference on real catalogs (1°/1.5° cone scans: 1 081 / 2 310 / 10 034 /
6 343 / 14 221 / 66 602 rows — all identical, NaN-aware, RA-wrap handled).

## Layout

```
setup.py            setuptools-rust: builds catshtm_rust.native at pip time
Cargo.toml          pyo3 cdylib "native" (depends on ../catshtm-rs)
src/lib.rs          #[pymodule] native — raw native-dtype bytes + numpy layout
catshtm_rust/       pure-python shell: astropy Table construction, units
```
