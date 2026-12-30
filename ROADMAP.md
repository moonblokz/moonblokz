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

## Later, not scheduled yet

Three larger subjects that have no place in the order yet. The first one is needed before most uses can start for real, because they depend on money that keeps its value. The other two add new abilities, and nothing has to wait for them.

### Tuning the economy

Every chain has its own currency, and its founder sets the rules of it: how much a new block earns, what a transaction and a registration cost, and what it costs to keep unspent amounts on the chain. The mechanisms exist, and these values can even be small programs that follow the size of the network. What is missing is the knowledge of which values work well together.

- Models and simulations of whole economies, from a village to a group of machines.
- A money supply that stays steady, or grows slowly, while fees take money out and new blocks bring it in.
- A registration price that stays low for a small network and rises as the network nears the size its radio and hardware can carry.
- Recommended settings that a founder can choose from. The rules of a chain are fixed when it is founded, so they have to be right before a chain carries real value.

### Smart contracts

The nodes already contain a small virtual machine, which computes such settings today. It was designed so that contracts can be built on it later. They will be small: a contract has to fit into one block, and it acts on rare, important events. In return, it can rely on something most blockchains lack: the participants are registered nodes, so a known node can sign that something happened in the real world.

- Payment held back until the agreed people confirm that the work is done.
- Goods that pass from hand to hand, and are paid for when they arrive.
- Pumps, chargers and gates that charge by a tariff.
- Booking a shared machine, or handing out rations of fuel and water.
- A simple way to write a contract, possibly by putting it together on a phone.

A contract will pay for the space it takes up in every node, and disappear when nobody pays for it any more. This is how the chain can stay small forever.

### Data over the same radio network

The mesh that carries the blocks could also carry other data, with a confirmation that it arrived: messages between people, readings of sensors, commands to machines. A community would get a means of communication along with its payments, and a farm could reach its sensors where there is no coverage. Nodes could be paid on the chain for passing the data on. The hard part is the radio: there is very little airtime, and the blocks must always come first.

## Follow it or help

The detailed plan, with every task and decision, is public too: the [plan](_bmad-output/planning-artifacts/epics.md), its [current state](_bmad-output/implementation-artifacts/sprint-status.yaml), and the [open questions](moonblokz-info/moonblokz-open-gaps-register.md). These are working documents, written for the development and not for reading through.

If you want to help, start with [CONTRIBUTING.md](CONTRIBUTING.md). If something is unclear, [ask](SUPPORT.md).
