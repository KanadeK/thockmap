# Security policy

## Supported version

Security fixes are applied to the latest `0.1.x` release while the project is in alpha.

## Reporting a vulnerability

Use the repository's **Security → Report a vulnerability** private advisory flow. Do not open a public issue containing exploit details, private recordings, or a proof of concept that affects other users. Include the affected version, operating system, minimal reproduction, impact, and any proposed mitigation. The maintainer will acknowledge a complete report as availability permits; this volunteer project offers no response-time SLA.

## Security boundary

ThockMap is an offline parser and report generator. WAV bytes, layout/report JSON, and filesystem paths are untrusted inputs. The application performs no network requests, shell execution, dynamic code loading, macros, or client-side JavaScript. Generated reports contain layout labels and derived measurements but not the source WAV. Formula-like layout fields are neutralized in CSV cells while JSON preserves their exact values.

ThockMap is not a malware scanner or sandbox. Analyze files you are legally allowed to handle, keep the tool updated, and inspect generated artifacts before publishing them.
