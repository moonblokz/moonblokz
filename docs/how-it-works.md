# How MoonBlokz works

This page tells the main ideas in a few minutes. The details are in the [knowledge base](../moonblokz-info/moonblokz-index.md). It describes the design; [the README](../README.md#what-works-and-what-does-not-yet) says which parts work today.

## The problem

A shared ledger needs everybody to agree on the order of payments. Most blockchains solve this with fast internet, strong computers and exact clocks. MoonBlokz has none of them:

- **The radio is slow and unreliable.** LoRa reaches far with little power, but it carries very little data, only one node at a time can speak in the same area, and messages get lost.
- **The device is small.** The first target has 264 KB of memory, and 2 MB of storage for everything.
- **There is no common clock.** A node only knows how much time has passed, not what time it is.

## The way of a payment

```mermaid
flowchart TD
    A["Anna's node signs a payment with a vote in it"] --> B["It spreads from node to node"]
    B --> C["The node with the most votes makes a block"]
    C --> D["Every node checks the block"]
    D --> E["New blocks are built on it"]
    E --> F["more than 50 blocks deep: final"]
    C -. "silent" .-> G["The next node steps in, a small group approves"]
    G --> D
```

## 1. Messages find their way

There is no router and no fixed route. A node that hears a new message may pass it on. If all of them did so at once, they would only disturb each other, so each node first asks whether it is worth it.

The nodes regularly measure how well they hear each other. From this, a node can estimate which neighbours have probably received the message already. It waits a little, and the one that can help the most speaks first. A node that hears that the others have done the work stays silent. Large blocks are sent in pieces, and a node that misses a piece or a whole block asks for it.

## 2. The nodes choose who makes the next block

Mining by computing power is impossible on such a device, and it would waste energy. Here **every transaction carries a vote** for a node, and the votes add up in the ledger itself. The node with the most votes makes the next block and gets the fees and a reward. Then its votes start again from zero, so the role moves around.

As every node has the same ledger, every node calculates the same order. Nobody has to announce who comes next. The plan is that a node votes for those that do the most for the network around it by passing messages on.

A block is made when enough payments are waiting to fill it, or after 15 minutes if there is at least one. When nothing happens, there is no block and no radio traffic for one. The founder of a chain can choose other times.

## 3. When the chosen node is silent

A node can lose power at any time. If the expected block does not come, the next node in the order may step in after a few minutes, and later the one after it. To stop a node from claiming this without a reason, a small group has to approve it with signatures. The group is drawn from the nodes that made blocks recently, in a way that everybody can check and that is very hard to influence.

## 4. When there are two versions

Two blocks can appear at the same time, or a hill can cut the network in two for an hour. Then the nodes hold different branches for a while. Each branch has a value, which comes from the votes of the nodes that built it, and when the parts meet again, every node changes to the most valuable one.

There is a limit: a node never gives up a block that is more than 50 blocks deep. Such a payment is final for that node. The price of this promise is that two parts of a network that were separated for very long stay two chains, and people have to decide which one goes on.

A node that signs two different blocks for the same place is found out: the proof goes into the chain, and the node loses its votes.

## 5. A chain that forgets

Most blockchains keep every block since the beginning. A microcontroller cannot. MoonBlokz keeps only the **last 504 blocks**, and some more for safety. I call this the *snake chain*: it moves forward at the head and disappears at the tail.

Nothing that still matters is lost. Before an old block falls off, whatever is still valid in it is written into a new block: the balances, the settings of the chain, and the amounts that nobody has spent yet. Carrying such an unspent amount costs a small fee each time, so forgotten small sums disappear by themselves and cannot fill the chain.

## 6. Joining and founding

A new node is registered by one that is already a member, which pays the price of the registration. This makes it expensive to flood the network with invented nodes.

Anybody can found a chain. The founder chooses its rules, for example the times, the fees and the greatest number of nodes, and signs them. They stay the same for the whole life of the chain.

## What it is not

- **Not fast.** A block holds about 18 simple payments, and it can take up to 15 minutes until one is made. The slow radio sets the limit; how much a real network can carry still has to be measured.
- **Not a worldwide network.** One chain is for one place or one group.
- **Not private.** Everybody in the network can read the payments.
- **Not safe against everything.** If somebody blocks the radio, the network stops. If too many of the active nodes work together against the others, they can disturb the order of the newest blocks. [How the code is checked](verification.md) and the [risk register](../moonblokz-info/moonblokz-algorithmic-risk-register.md) say where the limits are.

## Read on

- [Overview](../moonblokz-info/moonblokz-overview.md): goals and principles
- [Radio algorithms](../moonblokz-info/moonblokz-radio-algorythm.md)
- [The blockchain's algorithms, in short](../moonblokz-info/moonblokz-blockchain-algorithm-summary.md) and [in full](../moonblokz-info/moonblokz-blockchain-algorythm.md)
- [Security model](../moonblokz-info/moonblokz-blockchain-security-model.md)
- The [article series](https://medium.com/moonblokz) tells the same story step by step
