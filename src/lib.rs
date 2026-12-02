/// Native module of `catshtm_rust`: Python bindings over the `catshtm` core.
///
/// All numeric data crosses the boundary as **raw native-dtype bytes** plus a
/// numpy field layout — the Python shell (`catshtm_rust/__init__.py`) builds
/// astropy Tables without any per-value conversion.
use std::path::PathBuf;

use pyo3::exceptions::PyValueError;
use pyo3::types::{PyBytes, PyDict, PyDictMethods, PyList, PyString, PyTuple};
use pyo3::prelude::*;

// Embedded catshtm core (single-crate distribution; sources synced verbatim
// from the upstream development tree, anchor commit recorded in the repo log).
pub mod catalog;
pub mod celestial;
pub mod error;
pub mod htm;
pub mod io;
pub mod matmeta;
pub mod xmatch;

pub use catalog::{AngleUnit, Catalog, ConeSearchOptions};
pub use htm::HtmIndex;
pub use matmeta::ColMeta;
pub use xmatch::XmatchOptions;

use crate::catalog::{RawConeResult, RawPayload};

/// Return the on-disk subdirectory of a catalog (`script.get_CatDir`).
///
/// Well-known catalog names are mapped to their product directory; anything
/// else is used verbatim.
pub fn get_cat_dir(cat_name: &str) -> &str {
    match cat_name {
        "TMASS" => "2MASS",
        "TMASSxsc" => "2MASSxsc",
        "DECaLS" => "DECaLS/DR5",
        "GAIADR1" => "GAIA/DR1",
        "GAIADR2" => "GAIA/DR2",
        "GAIAEDR3" => "GAIA/DRE3",
        "GALEX" => "GALEX/DR6Plus7",
        "HSCv2" => "HST/HSCv2",
        "IPHAS" => "IPHAS/DR2",
        "NEDz" => "NED/20180502",
        "SDSSDR10" => "SDSS/DR10",
        "SDSSoffset" => "SDSS/DR14offset",
        "SpecSDSS" => "SpecSDSS/DR14",
        "SAGE" => "Spitzer/SAGE",
        "IRACgc" => "Spitzer/IRACgc",
        "UKIDSS" => "UKIDSS/DR10",
        "VISTAviking" => "VISTA/Viking/DR2",
        "VSTatlas" => "VST/ATLAS/DR3",
        "VSTkids" => "VST/KiDS/DR3",
        "ztfSrcLCDR1" => "./ZTF/SrcLCDR1",
        "ztfDR1var" => "./ZTF/ztfDR1var",
        "ATLASREFCAT2" => "ATLASREFCAT2",
        other => other,
    }
}

/// Return the on-disk file-name prefix of a catalog
/// (`script.get_CatBaseName`); currently the identity.
pub fn get_cat_base_name(cat_name: &str) -> &str {
    cat_name
}

fn py_err(exc: &str) -> PyErr {
    PyValueError::new_err(exc.to_string())
}

/// Resolve (root, dir, base): explicit parameters win; otherwise the catalog
/// name flows through the Python-catsHTM style name resolution.
fn resolve_paths(
    cat_name: &str,
    catalogs_dir: Option<String>,
    cat_dir: Option<&str>,
    base: Option<&str>,
) -> (PathBuf, String, String) {
    (
        PathBuf::from(catalogs_dir.as_deref().unwrap_or("./data")),
        cat_dir.unwrap_or(get_cat_dir(cat_name)).to_string(),
        base.unwrap_or(get_cat_base_name(cat_name)).to_string(),
    )
}

/// A list element that accepts any Python object.
fn any_list<'py>(py: Python<'py>, items: &[String]) -> PyResult<pyo3::Bound<'py, pyo3::types::PyList>> {
    let mut out = Vec::with_capacity(items.len());
    for s in items {
        out.push(PyString::new(py, s).into_any());
    }
    PyList::new(py, out)
}

/// Convert the native payload into a Python tuple:
/// `("recarray", bytes, [(name, typestr, offset)...], itemsize, nrows,
/// names, units)` or `("array2d", bytes, (nrows, ncols), names, units)`.
fn payload_to_tuple(py: Python<'_>, res: RawConeResult) -> PyResult<Bound<'_, PyTuple>> {
    let RawConeResult {
        payload,
        names,
        units,
        nrows,
    } = res;
    let names_list = any_list(py, &names)?;
    let units_list = any_list(py, &units)?;
    let kind = PyString::new(py, match &payload {
        RawPayload::Compound { .. } => "recarray",
        RawPayload::MatrixF64 { .. } => "array2d",
    })
    .into_any();
    match payload {
        RawPayload::Compound { layout, data } => {
            let mut field_rows: Vec<pyo3::Bound<'_, PyTuple>> = Vec::with_capacity(layout.fields.len());
            for ((n, t), &o) in layout.fields.iter().zip(layout.offsets.iter()) {
                field_rows.push(PyTuple::new(
                    py,
                    vec![
                        PyString::new(py, n).into_any(),
                        PyString::new(py, t).into_any(),
                        o.into_pyobject(py)?.into_any(),
                    ],
                )?);
            }
            let fields = PyList::new(py, field_rows)?;
            PyTuple::new(
                py,
                vec![
                    kind,
                    PyBytes::new(py, &data).into_any(),
                    fields.into_any(),
                    layout.itemsize.into_pyobject(py)?.into_any(),
                    nrows.into_pyobject(py)?.into_any(),
                    names_list.into_any(),
                    units_list.into_any(),
                ],
            )
        }
        RawPayload::MatrixF64 { data, nrows, ncols } => PyTuple::new(
            py,
            vec![
                kind,
                PyBytes::new(py, &data).into_any(),
                PyTuple::new(py, vec![
                    nrows.into_pyobject(py)?.into_any(),
                    ncols.into_pyobject(py)?.into_any(),
                ])?
                .into_any(),
                names_list.into_any(),
                units_list.into_any(),
            ],
        ),
    }
}

#[allow(clippy::too_many_arguments)]
#[pyfunction]
#[pyo3(signature = (cat_name, ra, dec, radius, units=None, catalogs_dir=None, cat_dir=None, base=None, only_cone=None, col_ra=None, col_dec=None))]
fn cone_search_bytes<'py>(
    py: Python<'py>,
    cat_name: &str,
    ra: f64,
    dec: f64,
    radius: f64,
    units: Option<&str>,
    catalogs_dir: Option<String>,
    cat_dir: Option<&str>,
    base: Option<&str>,
    only_cone: Option<bool>,
    col_ra: Option<usize>,
    col_dec: Option<usize>,
) -> PyResult<Bound<'py, PyTuple>> {
    let (root, dir, base_name) = resolve_paths(cat_name, catalogs_dir, cat_dir, base);
    let mut opts = ConeSearchOptions::default();
    if let Some(u) = units {
        opts.radius_units = crate::AngleUnit::parse(u).map_err(|e| py_err(&e.to_string()))?;
    }
    if let Some(v) = only_cone {
        opts.only_cone = v;
    }
    if let Some(c) = col_ra {
        opts.col_ra = c;
    }
    if let Some(c) = col_dec {
        opts.col_dec = c;
    }
    let cat = crate::Catalog::open_with_base(root, &dir, &base_name);
    let res = py
        .allow_threads(|| cat.cone_search_raw(ra, dec, radius, &opts))
        .map_err(|e| py_err(&e.to_string()))?;
    payload_to_tuple(py, res)
}

#[allow(clippy::too_many_arguments)]
#[pyfunction]
#[pyo3(signature = (cat_name, ra, dec, radius, units=None, catalogs_dir=None, cat_dir=None, base=None))]
fn search_htm_ind(
    cat_name: &str,
    ra: f64,
    dec: f64,
    radius: f64,
    units: Option<&str>,
    catalogs_dir: Option<String>,
    cat_dir: Option<&str>,
    base: Option<&str>,
) -> PyResult<Vec<i64>> {
    let (root, dir, base_name) = resolve_paths(cat_name, catalogs_dir, cat_dir, base);
    let radius_units = match units {
        Some(u) => crate::AngleUnit::parse(u).map_err(|e| py_err(&e.to_string()))?,
        None => crate::AngleUnit::Arcsec,
    };
    let cat = crate::Catalog::open_with_base(root, &dir, &base_name);
    let index = cat.index().map_err(|e| py_err(&e.to_string()))?;
    let radius_rad = radius_units.to_radians(radius);
    Ok(index
        .search_cone_with_sources(ra, dec, radius_rad)
        .into_iter()
        .map(|x| x as i64)
        .collect())
}

#[pyfunction]
#[pyo3(signature = (cat_name, catalogs_dir=None, cat_dir=None, base=None))]
fn number_of_trixels(
    cat_name: &str,
    catalogs_dir: Option<String>,
    cat_dir: Option<&str>,
    base: Option<&str>,
) -> PyResult<usize> {
    let (root, dir, base_name) = resolve_paths(cat_name, catalogs_dir, cat_dir, base);
    let cat = crate::Catalog::open_with_base(root, &dir, &base_name);
    cat.number_of_trixels()
        .map_err(|e| py_err(&e.to_string()))
}

#[allow(clippy::too_many_arguments)]
#[pyfunction]
#[pyo3(signature = (catname1, catname2, search_radius, units=None, catalogs_dir=None, output_dir=None, parallel=None))]
fn xmatch_2cats<'py>(
    py: Python<'py>,
    catname1: &'py str,
    catname2: &'py str,
    search_radius: f64,
    units: Option<&'py str>,
    catalogs_dir: Option<String>,
    output_dir: Option<String>,
    parallel: Option<usize>,
) -> PyResult<Bound<'py, PyDict>> {
    let root = PathBuf::from(catalogs_dir.as_deref().unwrap_or("./data"));
    let mut opts = XmatchOptions {
        search_radius,
        output: output_dir.map(PathBuf::from),
        ..XmatchOptions::default()
    };
    if let Some(u) = units {
        opts.radius_units = crate::AngleUnit::parse(u).map_err(|e| py_err(&e.to_string()))?;
    }
    if let Some(p) = parallel {
        opts.parallel = p;
    }
    let summary = py.allow_threads(|| {
        xmatch::xmatch_2cats(
            root,
            catname1,
            catname2,
            &opts,
            None::<fn(&xmatch::XmatchTrixelEvent)>,
        )
    });
    let summary = summary.map_err(|e| py_err(&e.to_string()))?;
    let dict = PyDict::new(py);
    dict.set_item("trixels_visited", summary.trixels_visited)?;
    dict.set_item("trixels_matched", summary.trixels_matched)?;
    dict.set_item("sources_processed", summary.sources_processed)?;
    dict.set_item("sources_matched", summary.sources_matched)?;
    Ok(dict)
}

#[pymodule]
fn native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(cone_search_bytes, m)?)?;
    m.add_function(wrap_pyfunction!(search_htm_ind, m)?)?;
    m.add_function(wrap_pyfunction!(number_of_trixels, m)?)?;
    m.add_function(wrap_pyfunction!(xmatch_2cats, m)?)?;
    m.add("CATA_VERSION", env!("CARGO_PKG_VERSION"))?;
    Ok(())
}
