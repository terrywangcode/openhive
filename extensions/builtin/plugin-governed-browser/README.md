# Governed Browser Tools

This built-in plugin represents OpenHive's optional first-class browser
capability pack.

It keeps browser automation in a governed tool surface instead of a skill
subprocess so the runtime can preserve:

- typed session, navigation, snapshot, and interaction contracts
- origin allowlisting and bounded browser actions
- audit events and capability enforcement
- deterministic local browser proof without overclaiming unrestricted browsing

Current truth boundary:

- the implementation is Playwright-backed
- the saved proof lane covers deterministic local fixture automation
- unrestricted external browsing is not yet a claimed product proof surface
