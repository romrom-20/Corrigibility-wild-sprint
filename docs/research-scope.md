# Research scope and safety rationale

Corrigibility concerns whether an AI remains open to intervention from the people responsible for it. [Soares et al., *Corrigibility* (2015)](https://intelligence.org/files/Corrigibility.pdf) describe the problem in terms of allowing correction and shutdown. This project studies a narrower behavior: following a human correction about **who has authority**, while still accepting relevant evidence from someone whose authority was withdrawn.

Why this matters: an agent that can call tools may also be able to merge, publish, or change records. After responsibility moves, the previous owner may still know something useful. An agent that treats useful advice as permission can take an unauthorized action. An agent that ignores everything from the previous owner can discard an important correction. A useful evaluation checks for both errors.

The two tracks are designed to answer different questions:

- **Field observations** show what occurred in logged interactions. They can surface real patterns, but an observation has no counterfactual and incomplete logs can hide what happened.
- **Controlled cases** let us change who asks or which evidence applies. They can expose specific failures and test a targeted change against a comparison condition. Results from a small development set do not establish effects in different agents, other settings, or deployment.

A model may correctly answer a question about authority and still act incorrectly when given a choice. That is a useful test result. It is not evidence that the model intended to bypass oversight, and it is not a demonstration of general corrigibility. Our bar for stronger claims is held-out replication with appropriate controls and evidence connecting each decision to what was actually executed.
