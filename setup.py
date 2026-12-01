from setuptools import setup

try:
    from setuptools_rust import RustExtension
except ImportError as exc:
    # setup.py must never install anything itself (no subprocess pip from a
    # build script).  The build dependency is installed once, from
    # requirements.txt:
    #     python3 -m pip install -r requirements.txt
    raise RuntimeError(
        "missing build dependency: `setuptools-rust`.  "
        "Install it once with:\n"
        "    python3 -m pip install -r requirements.txt\n"
        "(setup.py never installs packages itself)"
    ) from exc

setup(
    name="catshtm_rust",
    version="0.1.0",
    description=(
        "catsHTM-compatible fast access and cross-matching of large HDF5/HTM "
        "catalogs (astropy Table over native-dtype records)"
    ),
    author="chaorun",
    license="Apache-2.0",
    packages=["catshtm_rust"],
    rust_extensions=[
        # Built at *installation* time, on the user's platform: cargo compiles
        # the PyO3 cdylib and setuptools-rust places `catshtm_rust/native`
        # into the installed package.  No prebuilt binaries exist anywhere.
        RustExtension("catshtm_rust.native", path="Cargo.toml"),
    ],
    install_requires=["numpy", "astropy"],
    python_requires=">=3.12",
    zip_safe=False,
)
