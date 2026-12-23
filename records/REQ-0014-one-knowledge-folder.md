---
id: REQ-0014
title: "One folder holds the records and, where needed, the pages they rest on"
status: active
because: [FCT-0001, FCT-0004]
---

## Statement
The system MUST find the records of a repository in its folder `knowledge/` when that folder holds records, and otherwise in the older places. Pages about what others claim MAY stand beside them in `knowledge/sources/`. When that folder exists, the check MUST also fail on a page that lacks a required field, a source or a link to it, that is out of date, or whose confidence is higher than its sources allow, and on a record that cites a page that is missing, disputed or stale. A repository without that folder MUST NOT be asked for one.

## Acceptance
- Given a repository with records in `knowledge/`
- When it is checked
- Then those records are read

- Given a repository whose `knowledge/` holds other things and whose records are in an older place
- When it is checked
- Then the records in the older place are read

- Given a record that cites a page that is missing or disputed
- When it is checked
- Then the check fails and names the record and the page

- Given a page that lacks a source
- When it is checked
- Then the check fails and names the page and the fault
