# Yet Another Neural Net Tool (`yannt`)

Yet Another Neural Network Tool (yannt) aims to provide an analysis framework for deeper understanding of the anatomy of AI technologies in use.

Useful documentation:

1. [Overview](./docs/manual/1-overview.md)
2. [Getting Started ... with repo](./docs/manual/2-getting-started.md)
3. [Project Layout](./docs/manual/3-file-layout.md)
4. [Use Cases](./docs/manual/4-usecases.md)
5. [Developer Commentary](./docs/manual/5-developer-commentary.md)

Developer Environment Quick Start:

```sh
mkdir thirdparty ; cd thirdparty
git clone https://github.com/third-party-dev/yannt.git
cd yannt/packages
git clone https://github.com/third-party-dev/pparse.git thirdparty_pparse
git clone https://github.com/third-party-dev/thirdparty_docpub.git
cd ../..
./do enable-all
./do init list
# Choose a configuration to use
./do init <config-name>
yannt --help
```
