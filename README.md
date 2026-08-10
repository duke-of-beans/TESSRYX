# TESSRYX

Universal dependency intelligence: provenance tracking and blast-radius analysis for a knowledge system that has to keep working as its underlying facts change.

## The problem

Every conclusion in a large knowledge base depends on something else — a source, an earlier finding, an assumption made months ago. When one of those foundational pieces turns out to be wrong or gets superseded, almost nothing automatically re-checks what was built on top of it. The error just sits downstream, quietly, in things that look settled.

## What it does

TESSRYX tracks two things most systems don't: **provenance** — for any given conclusion, the actual chain of what it was derived from, traceable back to source — and **blast radius** — when something upstream changes, which downstream conclusions actually depend on it and need re-evaluation. Instead of trusting that everything is still consistent, the dependency graph itself can answer "if this turns out to be wrong, what else is affected?"

## Part of a system

TESSRYX is the dependency-intelligence layer for a larger cognitive-infrastructure stack. See [davidkirsch.me/builds](https://davidkirsch.me/builds) for the rest.
