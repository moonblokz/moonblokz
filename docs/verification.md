# How the code is checked

Most of the code of MoonBlokz is written by AI, and I do not read it. [AI.md](../AI.md) tells why, and what I check myself. This page describes the other half: the checks that the code has to pass, and what they do not show.

**In short:** the checks give good reason to believe that a node does what the documents say. They do not prove that the design is safe, and they do not replace a network that has run for months. No such network exists yet, and nobody outside the project has audited the code.

## Checks with every change

GitHub runs these for every pull request that touches code, and once a week, because new versions of other people's libraries can break something. All of them can be started locally with [`check.sh`](../check.sh).

| Check | What it shows |
|---|---|
| **Tests in three variants** | Every crate that uses signatures passes its tests with Schnorr and with both forms of BLS. Together more than 10,000 test runs; the blockchain alone has more than 1,300 tests. |
| **Builds for the device** | The firmware builds for the RP2040 with all three signature schemes. |
| **An outside project** | The crates can be used from another project, not only from here. |
| **Miri** | The blockchain, the votes and the waiting transactions build their large structures directly in raw memory, and they do it without undefined behaviour. The other crates of the chain forbid such code; the radio library is not checked this way. |
| **Formatting and Clippy** | Common mistakes. Clippy does not cover the radio library and the simulator yet. |

## Checks with every step of the development

The work is cut into small steps, called stories. A story that changes the blockchain also goes through these. They are started by hand, not by GitHub.

- **Faults put in on purpose.** For each behaviour that a story adds, the code is broken in a chosen place, and a test has to notice it. A test that cannot fail proves nothing.
- **The same answers on a different processor.** Nearly 2,000 recorded answers of the blockchain, to blocks, messages and queries, are compared between the computer and an emulated 32-bit processor. They must be equal to the last bit. These use the Schnorr signatures; before a release the two BLS schemes follow, together more than 3,000 answers.
- **Memory.** The size of the program, its memory and the deepest use of the stack are calculated from the finished firmware. A build that could run out of memory is not accepted.
- **A separate AI review.** Another session of the AI, which did not write the code, looks for faults in it. It finds some in nearly every story.
- **The decisions and their reasons** are recorded, and I go through them myself with a review page made for the story.

## Checks from time to time

- **On a real board.** The recorded answers were compared on a Raspberry Pi Pico as well: 3,230 answers in the three signature schemes, and none differed. Computing times are measured there too, because BLS needs many seconds for one check. The board is used when a change calls for it, and before a release.
- **Formal models.** Two parts of the protocol are also written down as models in [Quint](https://quint-lang.org): the tree of competing blocks in one node, and the life of a block among several nodes. A program then tries many thousands of random sequences of events, such as lost messages, restarts and a cheating node, and looks for one that breaks a promise. This has found real faults in the design, before and after they were built. The models are in [`moonblokz-model/`](../moonblokz-model).
- **The radio** is tested in the simulator, with up to hundreds of nodes, walls and collisions.

## What these checks do not cover

- **No complete network.** The blockchain and the radio have been tested apart from each other. Nodes that build one chain over the radio are the [next milestone](../ROADMAP.md#1-a-network-of-real-nodes-now).
- **The agreement of the network is not proven.** That one node keeps its own confirmed blocks is supported by the design, by tests and by a model. That all nodes reach the same chain, and that the chain never stops, rests on models and estimates, not on a proof. The [security model](../moonblokz-info/moonblokz-blockchain-security-model.md) says for each promise how it is supported.
- **The models are small.** They have a few nodes and very short chains, and they try random cases, not all of them. They describe the design; that the code follows it is shown by tests only.
- **Tests and code have the same author.** If the AI misunderstands a rule, it can write the wrong code and a test that agrees with it. The review pages, the separate reviews and the models are there to catch this, but they cannot promise it. The faults put in on purpose have the same limit: they show that the existing tests work, not that none is missing.
- **The simulator is a simplification.** Its radio waves follow a formula, not real houses, trees and weather.
- **The economy** of a chain has not been modelled ([roadmap](../ROADMAP.md#tuning-the-economy)).
- **No independent audit.** The cryptography comes from known open-source libraries, but how I use them has not been examined by an outside expert.
- **Physical attacks.** Somebody who holds a node in their hands can read its key.

The weaknesses I know of are listed in the [risk register](../moonblokz-info/moonblokz-algorithmic-risk-register.md). If you find one that is missing, please [tell me](../SECURITY.md).
