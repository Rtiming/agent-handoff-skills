# Agent Handoff Skills

[中文](README.zh-CN.md) · [v0.1.0 preview](CHANGELOG.md) · [Release files](https://github.com/Rtiming/agent-handoff-skills/releases/tag/v0.1.0)

Two plain-text skills help one assistant leave a decision and a next step for another. Use your own private notes service, or just copy a draft.

```mermaid
flowchart LR
    A["Chat A · Proof ready"] --> B{"Approved destination?"}
    B -->|Yes| C["Update one note and verify"]
    B -->|No| D["Unsaved draft"]
    C --> E["Chat B · Check the estimate"]
```

## Try it

1. Read [conversation-handoff](skills/conversation-handoff/SKILL.md) and [resume-handoff](skills/resume-handoff/SKILL.md). Import the corresponding ZIPs separately if your client accepts single-file skills. For a text editor, copy the instructions below the Markdown front matter.
2. Start with a fictional task. Say “The proof is ready. The quantity is undecided. Draft a handoff here.” Check that the draft does not claim an order was placed.
3. To share a note, connect the same trusted private destination in both clients. Ask the first assistant to save it there. Ask the second “Resume the exhibit proof. What is still open?” Verify the stored note in the destination.

For proactive handoffs, set an explicit preference in your client, naming the destination and scope. Here is a sample preference.

> For ordinary exhibit work, use my private Project Notes connector. When a decision changes or we wrap up, save a short handoff there and confirm it by reading it back. Skip off-the-record discussions. Never send messages or place orders.

## Limits

The skills supply instructions. They ship without accounts, connectors or a server. A connector needs search, read and write access to the intended notes. Version checks and receipts depend on its API. Without an authorized destination, the assistant can prepare a draft. Tool availability, automatic skill selection and confirmation prompts depend on the client. Nothing in these files runs in the background, crawls chat history or auto-updates an installed skill.

## Build and verify

Run these commands in a clean checkout with Python 3.10 or later. The build uses only the standard library.

```sh
python3 -m unittest discover -s tests
python3 scripts/package_skills.py
(cd dist && shasum -a 256 -c SHA256SUMS)
```

Each ZIP contains one root `SKILL.md`. On Linux you can also use `sha256sum -c SHA256SUMS` inside `dist`. The tests check package contents and reproducibility. Use the walkthrough above to check a real integration.

[Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
