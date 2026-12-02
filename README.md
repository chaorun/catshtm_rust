# catshtm_rust

Rust-accelerated Python package for [catsHTM](https://webhome.weizmann.ac.il/home/eofek/matlab/doc/catsHTM_Content.html)
large catalogs (HDF5/HTM format): cone search, cross-matching, trixel access —
returning **`astropy.table.Table`** with units attached.

基于 [catsHTM](https://webhome.weizmann.ac.il/home/eofek/matlab/doc/catsHTM_Content.html)
大数据表层(HDF5/HTM 格式)的 Rust 加速 Python 包:锥检索、交叉匹配、trixel 读取,
返回挂好单位的 **`astropy.table.Table`**。
<<<<<<< HEAD
国内云盘的星表来源可以参考https://github.com/chaorun/catsHTM/blob/master/CATALOGUES.md
=======

## Layout / Layout 说明

Single-crate distribution: the catshtm core sources are vendored in `src/`
alongside the PyO3 bindings — a bare clone of this repo builds on its own,
and the core modules are synced verbatim from the upstream development tree.
`make test` runs the embedded core unit tests; `make build` compiles natively.

单 crate 发行:catshtm 核心源码直接内嵌在 `src/`(与 PyO3 绑定同级),仓库
单 clone 即可构建;核心模块自上游开发树逐字节同步。`make test` 跑内嵌核心
单测,`make build` 原生编译。

>>>>>>> 2e1e76d (single-crate distribution: embed the catshtm core sources in this repo)
## Install — Option 1 (classic)  安装 — 方式一(经典)

Compile the PyO3 extension at setup time, inside your current environment.

在当前环境于 setup 阶段编译 PyO3 扩展(经典两步)。

```sh
python3 -m pip install -r requirements.txt
python3 setup.py install
```

`requirements.txt` = `numpy`, `astropy`, `setuptools-rust`.  If something is
missing, `setup.py` fails with an explicit message and *never* installs
packages by itself.

`requirements.txt` 包含 `numpy`、`astropy`、`setuptools-rust`。若缺依赖,
`setup.py` 会以明确报错退出,**绝不代装任何包**。

## Install — Option 2 (GitHub)  安装 — 方式二(GitHub 直装)

```sh
pip install git+https://github.com/chaorun/catshtm_rust
```

Isolated build environment: `setuptools-rust` is provisioned automatically by
pip; the only external requirement is the **Rust toolchain** (Option-1's
setup.py error path never fires here).

隔离构建环境:pip 自动备好 `setuptools-rust`;唯一的外部依赖是
**Rust 工具链**(方式一的报错逻辑在此不适用)。GitHub 仓库需可访问。

## Install — Option 3 (local)  安装 — 方式三(本地目录)

```sh
pip install .
```

Same as Option 2 from a local checkout.

同方式二,源为本地 checkout。

## Use — 用法

```python
import catshtm_rust as cr

t, names, units = cr.cone_search(
    "GAIADR3GSPC", 5.4978, 0.6211, 900,        # RA/Dec radians, radius arcsec
                                               # RA/Dec 弧度,半径 arcsec
    catalogs_dir="/data/nas/Catalogues/catsHTM",
)
t["ra"].unit        # 'rad' — ColCell units attached per column
                    # ColCell 单位逐列挂上(无法解析的列自动跳过)
t["teff"].unit      # 'K'
t.meta["colunits"]  # original unit strings  原始单位列表
t["ra", "dec"].write("cat.ecsv")
```

- `cone_search` returns `(Table, ColCell, ColUnits)` and **never truncates**
- `cone_search` 返回 `(Table, ColCell, ColUnits)`,**永不截断**
- `search_htm_ind` → 0-based trixel ids (`np.int64`)
- `number_of_trixels` → int
- `xmatch_2cats` → summary dict; `SaveResults=True` writes the
  original-named CSV outputs
- `CatDir` / `CatBaseName` support on-disk layouts whose directory name
  differs from the file prefix
- `CatDir` / `CatBaseName` 支持目录名与文件前缀不一致的布局
- Transport: the native module only (in-process; GIL released during heavy
  queries).  Data hosts without a Python workflow use the separate
  `catshtm_query` CLI / `catshtm_server` HTTP service from `catshtm-rs`.
- 数据宿主无 Python 工作流时,使用 `catshtm-rs` 提供的 `catshtm_query`
  CLI / `catshtm_server` HTTP 服务。

## Layout  项目布局

```
setup.py            setuptools-rust: builds catshtm_rust.native at pip time
                    setuptools-rust:pip 安装时编译 catshtm_rust.native
Cargo.toml          pyo3 cdylib "native" (depends on ../catshtm-rs)
                    pyo3 cdylib "native"(依赖 ../catshtm-rs)
src/lib.rs          #[pymodule] native — raw native-dtype bytes + numpy layout
catshtm_rust/       pure-python shell  纯 Python 壳:astropy Table 构造与单位
```
