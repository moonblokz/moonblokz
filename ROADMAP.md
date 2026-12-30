# Roadmap

What I am working on, and what comes after it. The order can change. There are no dates here: I build MoonBlokz alone, and I would rather not promise a day that I may miss.

[The README](README.md#what-works-and-what-does-not-yet) says what works today.

## 1. A network of real nodes (now)

The blockchain and the radio mesh each work on their own. In this step they are joined.

- Nodes send blocks and transactions to each other over the radio.
- The simulator runs complete nodes, so a whole network with its blockchain can be watched on one computer, and every node can be opened and inspected.
- Four real nodes on a desk run the same scenario as the simulator.

**Reached when** all nodes end that scenario with the same chain, although one of them was restarted and another one was lost on the way.

## 2. The first version you can install

- Finished firmware for the Raspberry Pi Pico with an SX1262 LoRa board. You set it up for your own network; nothing has to be compiled.
- A setup tool for the computer: keys, network settings, installation, transfers.
- Radio settings by region, with an airtime limit that the node keeps.
- A ready-made way to build the node into your own firmware, beside your own code.
- Documentation, tutorials, and first a long series of simulated tests with lost messages and divided networks.

You will be able to start your own network with it. I will not run a public one. The version will be experimental, and a chain started with it may have to be started again after a later change of the format.

**Reached when** somebody outside the project builds a working network from the website alone.

## 3. Better hardware: the ESP32-S3

- The node on the ESP32-S3, which has more memory, Bluetooth and WiFi.
- Sleep on both chips, with measured power consumption.

For a network that serves a community, this will be the much better hardware. If that is your goal, it is worth waiting for this step. The first version suits trying things out, or a network of devices that rarely move.

**Reached when** both kinds of boards keep one chain together.

## 4. A mobile application

- An open-source application for iPhone and Android, connected to a node nearby over Bluetooth.
- Balance, payment by QR code, history, and the state of the node.
- It can be used with a node's key, or without having a node at all.

**Reached when** a payment made on a phone is confirmed on the chain in both ways.

## 5. Ready for an outdoor test

- Units with a battery and a solar panel.
- Signed firmware updates over the air, with a way back if an update fails.
- Measurements sent over WiFi, so that they do not load the radio network that is being tested.

**Reached when** a few units run outdoors for several days without anybody touching them.

## Not scheduled yet

These are needed before MoonBlokz can hold real value, and they have no place in the order yet:

- an independent security audit;
- the return of a node that was away for so long that the others no longer keep the blocks it missed;
- protection against filling the ledger with a great number of tiny amounts.

## Follow it or help

The detailed plan, with every task and decision, is public too: the [plan](_bmad-output/planning-artifacts/epics.md), its [current state](_bmad-output/implementation-artifacts/sprint-status.yaml), and the [open questions](moonblokz-info/moonblokz-open-gaps-register.md). These are working documents, written for the development and not for reading through.

If you want to help, start with [CONTRIBUTING.md](CONTRIBUTING.md). If something is unclear, [ask](SUPPORT.md).
