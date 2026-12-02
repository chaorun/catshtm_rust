# Build entry points (plain Makefile; no hidden tool configuration).
.PHONY: build test

build: ## Native release build of the Python extension module
	cargo build --release

test: ## Run the embedded core unit tests
	cargo test
