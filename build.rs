fn main() {
    // When building the cdylib outside maturin, macOS must allow the Python
    // symbols (`_Py*`) to stay unresolved at link time; they are satisfied by
    // the hosting interpreter when the module is imported.  On Linux, shared
    // object linking with undefined symbols is tolerated by default.
    #[cfg(target_os = "macos")]
    {
        println!("cargo:rustc-link-arg=-undefined");
        println!("cargo:rustc-link-arg=dynamic_lookup");
    }
}
