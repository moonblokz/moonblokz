# Draft of `AI.md` for the public repository (Story 11.7)

**Used on 2026-12-30: the valid text is [`AI.md`](../../AI.md). This draft stays as a record.**

Source: Project Lead, 2026-12-26. Everything below the line is the text of `AI.md`; this header does not go into it.

Before publishing:

- refresh the numbers (counted on 2026-12-26: 649 decisions in the register, 68 story review pages for 83 finished stories, 1103 tests in the blockchain crate);
- check that every link works, and that `docs/verification.md` states what the checks do not cover, because this text promises it;
- keep the voice: first person, the Project Lead's own positions. He approves the final text.

Sources of the two examples: Story 7.5 D6 (DEC-376); the tie-break discussion of 2026-12-05 (Epic 8 code review; DEC-155 and DEC-156 stayed in force).

---

# How I use AI

I use AI as much as I can. Using it more, and using it better, is one of my goals in itself. I have two reasons.

**The rational one.** I am an engineer, and largely a manager too. If a tool gets me to a better result faster, I use it. By my estimate, MoonBlokz is several years of work for a team of 10 to 15 people. I am one person, and this is the way of working that gives me a chance.

**The personal one.** I enjoy every minute of it. Large projects usually drag you back and forth between fixing bugs and thinking about algorithms. Here I can stay with the algorithms and argue about them with a partner that thinks nothing like me. It is a bit like playing chess in your head.

Sometimes I turn out to be right, sometimes the AI does. That is the balance I want. If I were always right, the AI would add nothing to my thinking. If the AI were always right, I would add nothing.

## How it got here

The whole algorithmic foundation of MoonBlokz comes from me: how messages find their way through the radio mesh, how the nodes reach consensus by voting, the snake chain (a blockchain that drops its oldest blocks as it grows, so that it fits on a microcontroller), and the rest of the core ideas. The AI helped me test them, work out their details and build them. It did not invent them.

The way we work together grew step by step:

- **Cryptography and radio:** I wrote the first versions without AI, including my own Schnorr implementation, since replaced by an established library. AI code review arrived at the end of the radio work.
- **Telemetry and storage:** AI started writing code.
- **Blockchain:** by far the most complex part, and where today's process took shape. I follow the [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD): a detailed requirements document, split into epics and stories. Having one coherent process gives me a lot. I ask for every important decision to be talked through, and more than 600 are now recorded with their reasons and the rejected alternatives.

At the center is [moonblokz-info](https://github.com/petersallai/moonblokz-info), a structured knowledge base written to make the AI understand the whole subject. Along the way I added a decision register, a risk register, visual review pages and formal models.

## What I check, and what I don't

I don't read the code. I review the understanding.

I see no real chance of the AI deliberately deceiving me. What I do expect is that sometimes it won't fully understand an algorithm, or how that algorithm fits into the whole system. So my main job as a reviewer is to find the points where that deep understanding is missing, and to work out why. When I find the reason, the fix goes into the knowledge base too, not only into the code, so the same misunderstanding is less likely to come back.

I work from the proposal behind each decision and from the review pages, which show what was built and how it works. There are 68 of them so far, one for nearly every story. When I see a hole in an argument, I start digging and don't stop until I have turned it inside out. My mindset is somewhere between a strict examiner and a chess player: when I find a weak point, that is where I attack.

I ask for a visual version of almost everything, because inconsistencies are much easier to spot in a picture. I also have something to compare it with. The algorithms were deep in my head before AI joined the project, as my [Medium articles](https://medium.com/moonblokz) show. I look for the points that don't match my own picture.

The code itself is checked by other means: tests (more than 1,100 in the blockchain module alone), deliberately injected bugs that the tests must catch, formal models, separate AI code reviews and measurements on real hardware. [docs/verification.md](docs/verification.md) describes them, including what they don't cover.

## Two arguments

**One where I was right.** A rule said that a node should act on a transaction that "would have fitted" into a block. The AI recommended the literal reading: add up the sizes and compare them with the limit. I objected that this was not how it should work. It turned out that the literal rule would never fire when the block is full, which is exactly when it matters. The AI had followed the wording and missed the mechanism behind it. The final rule follows the way blocks are actually filled.

**One where the AI was right.** When two competing branches of the chain are worth exactly the same, I wanted the regular block creator's branch to win over the one made by a stand-in. It sounded obviously fair. The AI advised against it: the rule would overturn two earlier decisions and need extra memory for every branch, yet it would matter only at the very start of a chain, or for about one block after a rare coincidence. I dropped the idea. While thinking it over, I also found a deeper reason that the AI had not mentioned: in such a tie, the tie-break rule itself decides who the regular creator is, so there is nothing to build on.

That is how it works at its best: one of us is wrong, and the argument still leaves us with a better answer than either of us started with.

## Who is responsible

I am. The decisions are mine, and so are the mistakes.

---

> **How this declaration was made.** The same way as everything else here. The positions are mine; most of the English wording is the AI's. I did not ask for a text and sign it. I kept explaining what matters to me, round after round, until I felt that a way of thinking had clicked on the other side too. From then on the AI was not just rephrasing me. It checked my account of the project's history against the repositories and corrected it. It brought the first of the two examples above without being asked. When I asked for one where the AI was right, it searched our old discussions and threw out a promising candidate, because that idea had turned out to be mine. That is the moment I wait for in every piece of work.
