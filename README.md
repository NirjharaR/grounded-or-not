# Grounded or Not

Check an AI-generated answer against a reference policy. The checker uses the Python standard library and requires Python 3.9 or newer.

## Run the checker

Pass two UTF-8 plain-text files, policy first and answer second. The CLI prints a JSON array. Each entry contains the original claim, its verdict, policy excerpts, and a short explanation. Related excerpts can provide context for an unsupported verdict.

```sh
python3 checker.py examples/supported_policy.txt examples/supported_answer.txt
python3 checker.py examples/unsupported_policy.txt examples/unsupported_answer.txt
python3 checker.py examples/partial_policy.txt examples/partial_answer.txt
```

For Python callers, `from checker import check_answer` exposes `check_answer(policy, answer)`. Both arguments are strings.

### Example output

The third command above prints the following JSON.

```json
[
  {
    "claim": "Volunteers can borrow lanterns and volunteers may take home spare batteries.",
    "verdict": "PARTIALLY_SUPPORTED",
    "evidence": [
      "Volunteers may borrow lanterns."
    ],
    "explanation": "Component 1: The policy states this component with matching wording and qualifiers. Component 2: No relevant policy passage was found."
  }
]
```

Run the tests with:

```sh
python3 -m unittest -v
```

## Design Decision

Keyword overlap retrieves candidate evidence. A high similarity score can overlook a changed deadline or a missing condition, so the checker uses explicit rules to verify support. This reduces false positives at the cost of leaving some valid paraphrases unverified.

Deterministic rules keep results reproducible and the checker lightweight. Running locally with the standard library avoids the network access, credentials, and costs of an external LLM API.

## How it works

Each answer sentence or bullet produces one result. A conjunction can yield multiple components when each side has an apparent subject and a recognized finite verb. For example, “The gates are open and members receive badges” yields two components. The splitter keeps conditional, disjunctive, and common subordinate constructions together.

Shared keywords retrieve candidate policy excerpts. A component earns support through matching ordered tokens after limited normalization. For example, “can” maps to “may,” and a simple positive permission starting with “For 2 hours,” can match the same sentence with “for 2 hours” at the end. The comparison preserves quantities, units, negation, and qualifiers. A numerical conflict requires the surrounding wording and units to align after normalization.

For separate restrictions, the checker looks for the same subject, action, and object wording, or a requirement stated for the action generally, such as “Returns require a receipt.” A category-specific requirement such as “Electronics returns require a receipt” does not constrain a permission to return books.

- **SUPPORTED** means every component passes the wording checks. Components can cite different policy passages.
- **PARTIALLY_SUPPORTED** means at least one component passes, at least one remains unverified, and none explicitly conflict.
- **UNSUPPORTED** covers statements with no verified component and statements with an explicit conflict. For example, permission to return unused products leaves a claim about all products unverified.

## Limitations and proposed improvement

This is a wording-based heuristic. Most paraphrases, unit conversions, and quantities stated in substantially different wording remain unverified. The compound splitter recognizes a small set of verbs and can miss clauses with shared subjects or other verbs. Separate restriction matching can miss synonyms, pronouns, and category relationships such as “books” belonging to “merchandise.” It can also overgeneralize an action-wide requirement when its scope depends on a section heading. The checker collects evidence across components. Combining passages to establish a single component would require additional inference. Sentence splitting assumes simple prose and one bullet per line.

One improvement would be to carry explicit policy section headings into the scope of each passage, so a requirement under “Electronics” can be distinguished from a policy-wide requirement.
