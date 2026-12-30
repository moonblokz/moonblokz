# Contributing

Everyone is welcome. MoonBlokz is a one-person project so far, so even small help is visible.

**Questions first:** [SUPPORT.md](SUPPORT.md) shows how to get an answer. **A security problem** please never in public: see [SECURITY.md](SECURITY.md).

## What helps now

You do not have to write code.

- **Try the simulator** as [the README](README.md#try-it-without-hardware) describes, above all on Linux and Windows, and tell me what did not work.
- **Read and doubt.** Look for a mistake in [how it works](docs/how-it-works.md) or in the [knowledge base](moonblokz-info/moonblokz-index.md). The [known risks](moonblokz-info/moonblokz-algorithmic-risk-register.md) and the [security model](moonblokz-info/moonblokz-blockchain-security-model.md) show what I already know about; an attack that is missing there is the most valuable thing you can send.
- **Tell me about a use.** If you know a farm, a work site or a community that could use this, describe how they settle things today.
- **Share what you know** about LoRa in the field, embedded Rust, cryptography, or the economy of small currencies.
- **Bring it to newer hardware.** The node runs on the RP2040 today. A port to another chip needs a radio driver, a storage backend and a firmware of its own; the blockchain stays as it is. The ESP32-S3 is [my next target](ROADMAP.md#3-better-hardware-the-esp32-s3), and other boards are welcome too. Please open an issue first, so that we do not do the same work twice.
- **Build something around it:** a tool, a test, a scene for the simulator, an example.
- **Report a bug**, or fix one outside the core (see below).

## The core of the blockchain: no outside code yet

Thank you, but until the core algorithms of the blockchain are stable, I do not take code for them from others. They depend on each other so closely that I want to carry them through in one mental model, my own. This concerns the rules by which the nodes agree, and the form of the data they agree on: `moonblokz-blockchain`, `moonblokz-vote`, `moonblokz-mempool` and `moonblokz-chain-types`.

This will change later. Until then, a bug report, a doubt, a counterexample or a failing test for the core is just as welcome as anything else; only the change in the code will be mine.

## Where to write

- Something is broken: an [issue](https://github.com/moonblokz/moonblokz/issues). Please say what you did, what happened, and which system and commit you used.
- An idea or an opinion: the [discussions](https://github.com/moonblokz/moonblokz/discussions).

## Before you write code

Outside the core, small fixes can come as a pull request right away. **For anything larger, please open an issue first.** Many questions that look open were already decided, with reasons, and much of the next work is already planned; I do not want you to spend an evening on something that I then cannot accept.

Three things are special here:

- **Memory is scarce.** A node has 264 KB of RAM. Only what is needed goes into the code: no spare fields, no functions for later. The [rules](moonblokz-info/moonblokz-system-constraints.md) explain it.
- **All nodes must reach the same result.** A change that looks harmless can split a network, also in the crates around the core, such as the configuration or the storage.
- **Code and knowledge base change together**, in one pull request.

## Build and check

You need a recent stable [Rust](https://rustup.rs); for the firmware at least Rust 1.101 and `rustup target add thumbv6m-none-eabi`. Each crate is built from its own folder; there is no workspace at the root.

```sh
./check.sh                       # lists the groups of checks
./check.sh fmt                   # formatting
./check.sh crates schnorr        # tests and clippy of the smaller crates
./check.sh blockchain schnorr    # the blockchain
```

GitHub runs the same groups on every pull request, also with the other two signature schemes. Locally one scheme is enough to start with. [docs/verification.md](docs/verification.md) tells what else is checked.

## Pull requests

- One change in one pull request, with a sentence about why.
- A test that fails without your change, if it changes behaviour.
- `./check.sh fmt` and the group of the crate you touched pass.
- You may use AI, as I do. Please say so, and only send what you have understood and checked yourself.
- What you contribute is published under the [MIT license](LICENSE) of the project.

I read everything, but I am alone, so an answer can take some days.

## How the work is planned

I plan with [BMAD](https://github.com/bmad-code-org/BMAD-METHOD), a method for developing with AI agents. Its results are in `_bmad-output/`: the plan, one file for each story, and the reviews. Two files of the plan are only links there: the [requirements](moonblokz-info/moonblokz-blockchain-prd.md) and the [architecture](moonblokz-info/moonblokz-blockchain-architecture.md). You do not need BMAD to contribute. If you want to work with these files the way I do, install version 6.2.2 in the root of your clone:

```sh
npx bmad-method@6.2.2 install
```

Git ignores the installation, except two small settings files, `_bmad/core/config.yaml` and `_bmad/bmm/config.yaml`. The installer writes your own name and the date into them; please leave these changes out of your commits.

`AGENTS.md` holds the rules for AI assistants that work in this repository.
