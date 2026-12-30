# Security

MoonBlokz is under development and not ready for real value. There is no release yet and no public network, so nobody's money is at risk today. That makes it the best time to find weaknesses.

## Report a vulnerability

Please do not write about it in public first. Use **[Report a vulnerability](https://github.com/moonblokz/moonblokz/security/advisories/new)** on GitHub: only you and I can read it. You need a GitHub account.

Useful to know: what an attacker can do, what they need for it, and how to repeat it. A description is enough; a program that shows it is welcome but not needed.

I work on MoonBlokz alone. I read every report, answer as soon as I can, and tell you what I found and what I plan. When it is fixed, I publish the problem and name you as the finder, if you wish. There is no paid reward.

## What to report

- a way to make nodes accept a false block, a false signature or money from nothing;
- a message that stops a node, fills its memory or makes it lose its chain;
- a way for a few nodes to split the network or to hold it up, beyond what is listed below;
- a mistake in the use of the cryptography, or a private key that can leave the node.

The **newest state of `main`** counts; there are no older versions to repair.

## Already known

Many weaknesses of the protocol are known and written down, with the reason why they are accepted or when they will be handled. You can discuss these in public:

- the [risk register](moonblokz-info/moonblokz-algorithmic-risk-register.md): the known risks of the algorithms;
- the [security model](moonblokz-info/moonblokz-blockchain-security-model.md): what the blockchain protects against, and under which conditions;
- the [open gaps](moonblokz-info/moonblokz-open-gaps-register.md).

If you are not sure whether something is already known, report it privately. A double report does no harm.

Two limits come from the nature of the system: anyone can disturb a radio channel with a strong enough transmitter, and anyone who holds a node in their hands can read its memory.
