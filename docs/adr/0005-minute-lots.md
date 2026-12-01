# ADR-0005: Minutes as expiring lots

- Status: accepted

## Decision
Each purchase, grant or bundle creates a lot `{seconds_left, expires_at}`. Balance = sum of live lots. Spending
walks lots by soonest expiry.

## Why
Packs have different validity (30–90 days). One balance number with one expiry either cheats the user or the
business. Lots also make Face + Voice bundles a row each, and refunds a matter of zeroing one lot.
