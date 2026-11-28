# Spring Shield protection catalogue

## Purpose and scope

This is the proposed protection specification for Spring Shield and the application it protects: a system where several companies manage employees, computers, software access, repair requests, purchases, suppliers, invoices and documents.

The catalogue defines **54 application protection checks (P01 to P54)** and **10 controls protecting Spring Shield and its AI agents (P55 to P64)**. These are defined requirements, not implemented features. Related checks can share Java code; changing the same rate limit on ten endpoints does not count as ten different protection mechanisms.

Each entry says what the rule does, gives a concrete example, lists its adjustable settings, and explains what information or integration is needed to enforce it.

## Where the protection runs

Some checks inspect an HTTP request directly, such as a method or body-size limit. Some need the signed-in user's verified identity. Others need facts that only the application knows, such as who owns an invoice or whether a purchase was approved.

For these application-aware checks, the application supplies trusted information and invokes the check before the action. Critical ownership and workflow rules also remain enforced in the database/service transaction. A filter cannot infer them from a URL.

File inspection, outbound connections, generated responses and background jobs need dedicated integrations at those operations. Standard authentication and secure coding remain part of the application. Spring Shield must never turn a denial from ordinary application security into permission. This division follows the principles in [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) and [company data separation guidance](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html).

Not every control is an operator-switchable setting. Mandatory security requirements remain enforced even if an optional dynamic policy is disabled.

## How a configured rule is identified

A saved rule contains:

- A stable ID and readable name.
- Its service and environment.
- Its company scope where relevant.
- The operation or route pattern and HTTP methods it covers.
- The protection check to run and that check's settings.
- The permitted enforcement response, or observation mode where safe.
- Activation, expiry, revision and change reason.

The dashboard saves these values; Java code gives the check its behavior. One route pattern can cover several endpoints, and one request can match several rules. Ordinary authorization still runs when every dynamic check allows continuation.

Observation mode records what an optional check would do. It does not disable mandatory authentication, ownership or transaction validation.

## Catalogue at a glance

- **P01 to P06:** Accounts and service identities.
- **P07 to P13:** Company separation and record permissions.
- **P14 to P20:** Abuse limits and emergency restrictions.
- **P21 to P28:** Incoming requests and submitted data.
- **P29 to P36:** Files and attachments.
- **P37 to P43:** Approvals and business changes.
- **P44 to P48:** External connections and temporary links.
- **P49 to P54:** Responses exports and security records.
- **P55 to P60:** Spring Shield policy management.
- **P61 to P64:** AI investigation and security testing.

## Accounts and service identities

Authentication mechanisms should use established identity integrations. See [OWASP authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) and [REST security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html).

### P01 Require a verified identity

**Rule and example:** Reject anonymous access to private company records. Sara must sign in before opening her equipment list.

**Settings:** Protected operations; explicitly public operations.

**How it is enforced:** Use Spring Security's verified identity. Token signature, issuer, audience and expiry validation belong to the authentication integration, not a homemade JWT checker.

### P02 Reject disabled accounts

**Rule and example:** An employee who has left the company cannot keep using a previously issued session.

**Settings:** Account-status source; maximum status-cache age.

**How it is enforced:** Needs current account status from the identity service. Define how quickly account suspension reaches every service.

### P03 Reject revoked credentials

**Rule and example:** Reject a session or API key that an administrator has explicitly revoked, even if its original expiry has not arrived.

**Settings:** Revocation source; credential identifiers; maximum refresh delay.

**How it is enforced:** Needs session/API-key revocation integration. This differs from disabling the whole account.

### P04 Require a recent identity check

**Rule and example:** Before changing a supplier's bank details, require the user to verify their identity again if their last verification is too old.

**Settings:** Sensitive operations; maximum authentication age.

**How it is enforced:** Reads a trusted authentication timestamp and uses the identity provider's reauthentication flow.

### P05 Require a second login factor

**Rule and example:** Require verified two-factor authentication before granting administrator access.

**Settings:** Protected operations; accepted authentication strength.

**How it is enforced:** Reads verified authentication evidence. A client-supplied field saying mfa=true is not evidence; Spring Shield does not implement the second factor itself.

### P06 Limit what service credentials can do

**Rule and example:** The repair service's credentials may read equipment details but cannot approve a purchase.

**Settings:** Service identity; allowed operations and permission scopes.

**How it is enforced:** Use authenticated service identity and verified scopes. Being on an internal network is not permission.

## Company separation and record permissions

Company and record checks need trusted application context. See [OWASP multi-tenant security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html).

### P07 Reject an unauthorized company selection

**Rule and example:** An Atlas employee cannot switch a request's company identifier to Boreal and become a Boreal user.

**Settings:** Trusted company-membership source; permitted company-switching paths.

**How it is enforced:** The application establishes company membership from verified identity. Never trust an arbitrary company header on its own.

### P08 Require the record to belong to the permitted company

**Rule and example:** Reject access to Boreal's invoice when an Atlas employee changes the invoice ID in a URL.

**Settings:** Record types; trusted company-owner lookup; explicitly authorized sharing.

**How it is enforced:** Needs the application's database-backed ownership check before reading or changing the record. Apply it to every item in lists, batches and background jobs as well as direct lookups.

### P09 Limit access to permitted departments or sites

**Rule and example:** A technician assigned to the Casablanca office cannot change equipment assigned only to the Rabat office.

**Settings:** Permitted department/site relationships; operations.

**How it is enforced:** Needs authoritative employee and equipment assignments. Explicit company-wide roles can have wider scope.

### P10 Limit actions by role

**Rule and example:** A technician may update a repair but cannot approve a purchase reserved for a manager.

**Settings:** Operation; allowed roles.

**How it is enforced:** Uses verified roles and the application's existing authorization. A configurable Shield restriction may tighten access, but cannot override an application denial.

### P11 Require ownership or an assigned relationship

**Rule and example:** A supplier can view its own invoices; a technician can update repairs assigned to them.

**Settings:** Record relationship; operation; explicitly privileged roles.

**How it is enforced:** Needs application-owned relationships, not merely a role name. This is separate from company separation: two suppliers can work with the same company.

### P12 Prevent changes to protected fields

**Rule and example:** An employee editing their phone number cannot include role=ADMIN or change the company owning their record.

**Settings:** Fields writable per operation and caller role.

**How it is enforced:** Check parsed fields before binding them into stored objects. Dedicated application request objects remain necessary.

### P13 Expire temporary delegated access

**Rule and example:** A temporary support worker loses access to a customer's repair documents after their support grant expires.

**Settings:** Grant duration; permitted records/actions; revocation.

**How it is enforced:** Needs a server-stored delegation grant bound to the person, company and purpose. It never grants wider rights than the delegator may give.

## Abuse limits and emergency restrictions

### P14 Limit request frequency

**Rule and example:** Reject excess requests when one caller repeatedly invokes an API.

**Settings:** Maximum requests; window; burst allowance; key such as user, company, IP or service.

**How it is enforced:** Uses atomic shared counters. User and IP variants are settings of this rule, not extra catalogue entries. Define trusted proxy handling for IP identity.

### P15 Limit simultaneous operations

**Rule and example:** Allow a user only a configured number of export jobs running at once.

**Settings:** Concurrent limit; identity scope; lease timeout.

**How it is enforced:** Needs atomic acquisition/release and job lifecycle signals, including crash recovery. Request frequency alone does not limit long-running jobs.

### P16 Limit transferred data over time

**Rule and example:** Pause further downloads when a caller exceeds the configured total byte allowance.

**Settings:** Upload/download direction; bytes; period; identity scope.

**How it is enforced:** Count actual transferred bytes using streaming/storage integration. A per-file size limit does not enforce a daily transfer allowance.

### P17 Slow repeated failed authentication

**Rule and example:** Temporarily restrict further password guesses after recorded authentication failures.

**Settings:** Failure threshold; observation window; cooldown; account/source combination.

**How it is enforced:** Needs genuine authentication outcomes. Do not count every HTTP 401 as a wrong password. Account-based restrictions need care because someone can deliberately lock out another user.

### P18 Restrict rapid record guessing

**Rule and example:** Temporarily challenge or restrict a caller probing many different invoice IDs with repeated denied or missing results.

**Settings:** Distinct-record threshold; time window; response criteria; temporary action.

**How it is enforced:** Needs normalized record identities and outcome signals. This is a suspicion signal, not proof of an attack; first evaluate legitimate browsing patterns.

### P19 Limit costly work per company

**Rule and example:** Prevent one company from consuming all report-generation capacity with expensive jobs.

**Settings:** Operation weights; total budget; refill period; company scope.

**How it is enforced:** Needs job admission and server-calculated work estimates. Do not let the caller declare an artificially low cost.

### P20 Temporarily disable an operation

**Rule and example:** During an incident, stop document exports while ordinary equipment viewing stays available.

**Settings:** Service; operation/path; HTTP method; company scope if applicable; expiry; reason.

**How it is enforced:** Direct request/method restriction. Only requests that have not yet passed enforcement are stopped; this is containment, not a repair of the underlying bug.

## Incoming requests and submitted data

Validation constrains accepted input; it does not replace authorization or safe database queries. See [OWASP input validation](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html).

### P21 Restrict HTTP methods

**Rule and example:** Reject an unexpected DELETE request to a read-only equipment operation.

**Settings:** Allowed methods per operation.

**How it is enforced:** Enforce against the application's actual route and normalized method. Preserve explicitly required framework behavior.

### P22 Restrict request formats

**Rule and example:** A JSON API rejects an unexpected XML body.

**Settings:** Allowed content types; supported encodings.

**How it is enforced:** The actual parser must agree with the declared format. A header check alone does not validate the body.

### P23 Limit request body size

**Rule and example:** Stop an oversized invoice upload before accepting the whole body.

**Settings:** Maximum bytes per operation.

**How it is enforced:** Count real bytes while reading, including requests without a trustworthy Content-Length. Connector limits provide another boundary.

### P24 Limit parser complexity

**Rule and example:** Reject JSON nested so deeply that parsing would consume excessive resources.

**Settings:** Maximum depth; token/string sizes; object-member count.

**How it is enforced:** Configure or wrap the real parser before it fully parses the body. A filter that first loads everything has already incurred the cost.

### P25 Validate submitted fields

**Rule and example:** Reject negative purchase quantities, unknown fields, invalid dates or an overlong ticket title.

**Settings:** Required/allowed fields; types; value ranges; lengths; supported formats.

**How it is enforced:** Validate parsed data using explicit schemas. These are settings of one validation family, not a separate 'protection type' for every field.

### P26 Reject ambiguous repeated values

**Rule and example:** Reject two different companyId values where the API expects one value.

**Settings:** Single-value parameters; duplicate JSON-key handling.

**How it is enforced:** Align parser and validation behavior. Legitimate array parameters remain allowed where explicitly defined.

### P27 Limit batch size

**Rule and example:** Reject a request trying to update too many employees in one call.

**Settings:** Maximum items per batch operation.

**How it is enforced:** Count items and authorize each item individually. A single HTTP request may contain thousands of operations.

### P28 Restrict query options

**Rule and example:** Reject an equipment search requesting an unsupported sort field or an excessive page size.

**Settings:** Allowed filters/sorts; page-size ceiling; supported operators.

**How it is enforced:** Map approved options to safe queries. SQL values still use bound parameters; the policy cannot make unsafe SQL string concatenation safe.

## Files and attachments

File handling needs several cooperating controls and actual inspection/storage integrations. See [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).

### P29 Restrict actual file formats

**Rule and example:** Reject an executable renamed invoice.pdf.

**Settings:** Allowed extensions and detected formats; parser policy.

**How it is enforced:** Needs content-aware inspection of supported formats. Filename, MIME header or a short signature alone cannot prove a file harmless.

### P30 Limit attachment count

**Rule and example:** Reject a repair report with more attached files than permitted.

**Settings:** Maximum files per request or record.

**How it is enforced:** Enforce both multipart limits and application attachment-count updates where relevant.

### P31 Prevent unsafe filenames

**Rule and example:** Reject unsafe names and prevent a user-selected name from overwriting a stored file.

**Settings:** Display-name length/characters; generated storage-name policy.

**How it is enforced:** The storage layer generates its own identifier. The user's filename is display data, not a filesystem destination.

### P32 Keep file operations inside approved storage

**Rule and example:** Stop a document operation from reading or writing outside its permitted company storage root.

**Settings:** Permitted roots; read/write modes; company scope.

**How it is enforced:** Needs file/storage adapters with canonical resolution and safe handling of symlinks and races at use time. A URL filter alone cannot enforce this.

### P33 Keep archive entries inside the extraction folder

**Rule and example:** Reject a ZIP entry that would write outside the intended extraction directory.

**Settings:** Extraction root; entry-name policy; link policy.

**How it is enforced:** Needs the actual archive extractor. Validate every entry and links before writing.

### P34 Limit archive expansion

**Rule and example:** Reject a small compressed upload that expands into excessive data or deeply nested archives.

**Settings:** Uncompressed bytes; entry count; nesting depth; execution budget.

**How it is enforced:** Enforce limits during extraction, including streamed output. The compressed upload size alone is insufficient.

### P35 Require a clean malware-scan result before release

**Rule and example:** Keep an invoice attachment unavailable while it is unscanned, infected or cannot be scanned.

**Settings:** Required scanner; accepted verdict; timeout; quarantine behavior.

**How it is enforced:** Integrate a scanner. Bind its verdict to the exact stored file hash/version; do not invent a malware detector in a filter. A clean verdict is not a guarantee of safety.

### P36 Restrict active document content

**Rule and example:** Reject supported office attachments containing disallowed macros or active content.

**Settings:** Supported document formats; prohibited active features; parser limits.

**How it is enforced:** Needs format-aware parsers or a document-sanitization service. Unsupported or encrypted documents need an explicit reject/quarantine decision.

## Approvals and business changes

Server-side approval state and final execution checks are essential. See [OWASP transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html).

### P37 Enforce allowed workflow steps

**Rule and example:** Reject a purchase that jumps directly from draft to ordered.

**Settings:** Allowed state transitions by operation and role.

**How it is enforced:** Needs current server-side record state and a check in the same transaction that changes it.

### P38 Require approval before execution

**Rule and example:** Reject a software-access grant or purchase submission without the required approval.

**Settings:** Protected actions; required approval stages/count; authorized approvers.

**How it is enforced:** Needs approval records linked to the exact requested action. The browser saying approved=true is not evidence.

### P39 Prevent self-approval

**Rule and example:** A person requesting a laptop cannot be the person approving that same request.

**Settings:** Operations requiring separation; requester/approver identities.

**How it is enforced:** Check identities against stored request and approval records. This checks who approves, separately from whether approval exists.

### P40 Invalidate approval when important details change

**Rule and example:** Changing a purchase's amount or supplier requires a new approval.

**Settings:** Approval-bound fields; expiry; action binding.

**How it is enforced:** Bind approval to the approved record version or canonical details. Check that binding at execution.

### P41 Enforce approval authority limits

**Rule and example:** A team manager cannot approve a purchase above their authorized spending ceiling.

**Settings:** Role/approver thresholds; currency; escalation route.

**How it is enforced:** Needs authoritative amount, currency and approver authority; never compare mixed currencies without a defined conversion policy.

### P42 Prevent duplicate execution

**Rule and example:** Retrying the same purchase submission must not create two supplier orders.

**Settings:** Protected operations; retry-key scope; request fingerprint; retention.

**How it is enforced:** Needs transactional deduplication/outbox integration and downstream support where applicable. Store completion and return the previous result for a valid retry; do not claim universal exactly-once execution.

### P43 Reject stale conflicting updates

**Rule and example:** An old browser page cannot silently overwrite a more recent equipment assignment.

**Settings:** Operations requiring version checks; conflict response.

**How it is enforced:** Needs atomic database version checking when saving. Reading a version and then writing without a condition leaves a race.

## External connections and temporary links

Outbound URL checks must cover resolution and actual connections. See [OWASP SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

### P44 Restrict outbound destinations

**Rule and example:** A supplier-document import cannot make the server contact an unapproved internal address.

**Settings:** Allowed HTTPS hosts/ports; address ranges; redirect policy; timeouts.

**How it is enforced:** Needs an outbound HTTP adapter. Validate DNS resolution and the actual connection destination, and recheck redirects; keep network egress restrictions too.

### P45 Verify incoming integration messages

**Rule and example:** Reject a forged supplier callback claiming an order was delivered.

**Settings:** Trusted sender; signature scheme; key reference; signed fields.

**How it is enforced:** Verify the exact signed bytes using established cryptography before applying changes. API credentials or signatures belong to a registered integration.

### P46 Reject replayed integration messages

**Rule and example:** A valid supplier callback captured earlier cannot be processed again as a new event.

**Settings:** Event identifiers; timestamp tolerance; replay retention.

**How it is enforced:** Needs atomic deduplication bound to the sender and business processing. Define legitimate delivery retries separately.

### P47 Bind temporary download links to their permission

**Rule and example:** Reject an expired or altered link, or a link used for a different document.

**Settings:** File/version; company; expiry; intended user if required; usage limit.

**How it is enforced:** Needs signed server-generated grants plus current authorization where required. Single-use links require atomic consumption.

### P48 Keep outgoing credentials tied to their destination

**Rule and example:** A redirect cannot cause the supplier's API key to be forwarded to another host.

**Settings:** Credential reference; permitted destination; permitted headers.

**How it is enforced:** Needs the outbound client/secret-provider integration. Redirect handling must strip credentials unless the new destination is explicitly authorized.

## Responses exports and security records

### P49 Restrict returned fields

**Rule and example:** An employee viewing an equipment record does not receive finance-only fields or software license secrets.

**Settings:** Fields allowed for each operation, role and company context.

**How it is enforced:** Needs application response models or serialization integration. Avoid blindly rewriting arbitrary response text.

### P50 Limit records in exports

**Rule and example:** Reject or constrain an export exceeding the permitted record count.

**Settings:** Record ceiling; role; operation; approved larger-export flow.

**How it is enforced:** Enforce in query/job creation before materializing the complete result; company/record permissions still apply to every exported item.

### P51 Limit generated response size

**Rule and example:** Stop an endpoint from generating an unbounded response.

**Settings:** Maximum generated bytes; operation; supported response strategy.

**How it is enforced:** Needs bounded serialization or file generation before publication. For streaming, termination may be possible but a clean replacement error may not be possible after bytes are sent.

### P52 Prevent caching of sensitive responses

**Rule and example:** Mark sensitive employee and invoice responses so compliant browsers and shared caches do not store them.

**Settings:** Sensitive operations; required cache headers.

**How it is enforced:** Set appropriate response headers. This cannot stop an authorized user from intentionally copying content.

### P53 Prevent internal details in error responses

**Rule and example:** An API error must not return a database password, internal query or Java stack trace.

**Settings:** Public error format; permitted details; correlation identifier.

**How it is enforced:** Use central exception handling. Retain safe diagnostic detail in restricted server logs, not in the client response.

### P54 Keep secrets out of security events

**Rule and example:** A blocked login event must not contain the password or full access token.

**Settings:** Allowed event fields; redacted fields; maximum lengths; retention.

**How it is enforced:** Use structured event construction and minimization before publishing. Redaction patterns cannot guarantee detection of every secret in arbitrary free text.

## Spring Shield policy management

### P55 Restrict who can change policies

**Rule and example:** A company security administrator cannot modify another company's protection rules.

**Settings:** Administrator permissions; company/service/environment scope.

**How it is enforced:** Enforce in the central management backend on every read and write, with attributable audit records.

### P56 Reject invalid policy definitions

**Rule and example:** Reject unknown protection types, negative thresholds, invalid paths or unsupported settings.

**Settings:** Supported schemas/types; safe parameter bounds; matcher limits.

**How it is enforced:** Validate before activation and again before installation. Reject a policy whose required integration is unavailable rather than claiming it is enforced.

### P57 Authenticate policy updates

**Rule and example:** Reject a policy update sent by an unauthorized publisher or loaded from an untrusted source.

**Settings:** Trusted management identity; service identity; broker permissions; transport trust.

**How it is enforced:** Use authenticated distribution/fetching and strict scope checks. A message containing a claimed version number is not proof of authenticity.

### P58 Prevent stale policy replacement

**Rule and example:** An old delivered message cannot replace a newer installed policy.

**Settings:** Policy-set revision; service/environment scope.

**How it is enforced:** Compare complete validated revisions and replace the snapshot atomically. Rollback publishes old content under a new higher revision.

### P59 Expire temporary restrictions

**Rule and example:** A temporary emergency block must stop applying when its approved lifetime ends.

**Settings:** Activation and expiry timestamps; permitted maximum duration.

**How it is enforced:** Evaluate expiry at enforcement time. Expiry returns to remaining policies and normal application security, never blanket permission.

### P60 Require approval for the exact AI change

**Rule and example:** The AI cannot directly activate a changed limit. An authorized person must approve the exact proposal.

**Settings:** Approver permission; proposal content/hash; base policy revision; approval expiry.

**How it is enforced:** The backend validates and applies the approved change through normal policy versioning. Changed proposal content or intervening policy changes require a fresh decision.

## AI investigation and security testing

### P61 Restrict the investigator's tools and data

**Rule and example:** An instruction hidden in a support ticket cannot give the investigator a write tool or another company's records.

**Settings:** Allowed tools; company/service scope; allowed data fields.

**How it is enforced:** The tool-running code enforces permissions on every call using server-owned context. Treat retrieved text as untrusted data; prompt wording alone is not an access control.

### P62 Restrict security-test destinations

**Rule and example:** The testing agent can send requests only to explicitly approved test services.

**Settings:** Test environment; allowed hosts/ports; permitted test actions; test credentials.

**How it is enforced:** Enforce destinations in the tool runner/proxy, including redirects and resolution. Tests are isolated from real suppliers and production systems.

### P63 Bound agent work and test traffic

**Rule and example:** Stop a looping investigator or a test run exceeding its request allowance.

**Settings:** Maximum steps; elapsed time; tokens/cost if applicable; request rate/count; concurrency; cancellation.

**How it is enforced:** Enforce in the runner and tool gateway, including retries and nested actions. Provide an immediate stop control.

### P64 Require evidence before marking a finding confirmed

**Rule and example:** A claim that company data leaked remains unverified until a controlled test captures the relevant evidence.

**Settings:** Required evidence fields; approved assertions; redaction; result states.

**How it is enforced:** Attach actual request/response or test-result references. Confirmation checks the expected permission and the observed result; a status code or the model's statement alone is insufficient.

## Security requirements that also belong in the application

The security-testing agent should check these too. They are not promised as automatic fixes provided by the HTTP filter:

- **SQL injection:** application database calls use parameterized queries; approved dynamic identifiers are mapped explicitly. Blocking a few suspicious words is not a general SQL-injection solution.
- **Script injection in pages:** the dashboard safely encodes displayed text; supported rich text uses a suitable sanitizer. A script pasted into a support ticket must not execute in the viewer.
- **Forged browser actions:** cookie-authenticated state-changing requests use established CSRF protection. Decide this from the authentication model rather than applying a universal header rule.
- **Unsafe XML or object parsing:** use safe parsers and formats; reject unneeded XML and unsafe object-deserialization paths. A generic request filter does not see every internal parser.
- **Command injection:** avoid passing user input into a shell. If a legitimate feature starts a process, use fixed approved programs and strictly controlled arguments.
- **Credential protection:** established password hashing, secure credential storage, TLS, and correctly configured session cookies belong in the identity/application infrastructure.
- **Database, cache and storage separation:** company identifiers must be included and enforced in queries, cache keys, storage access and asynchronous work. A successful URL-level check alone does not prove separation.
- **Business consistency:** database constraints and atomic transactions prevent such errors as assigning the same laptop to two people at the same time.
- **Infrastructure and dependencies:** network access controls, patched libraries, resource limits and edge protection are still required. Spring Shield cannot stop a network flood before it reaches the server.

Input checks are one layer; [OWASP input validation](https://cheatsheetseries.owasp.org/cheatsheets/Input_Validation_Cheat_Sheet.html) explicitly distinguishes them from safe SQL use, output encoding and authorization. [OWASP multi-tenant security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) covers separation beyond individual HTTP requests.

## What the AI agents do with this catalogue

**The security-testing agent** turns a selected rule into controlled tests. For P08, it signs in as an Atlas employee and requests a fixture belonging to Boreal; then it checks whether protected data or a forbidden change was actually possible. It also runs an allowed Atlas request to distinguish working protection from a broken application. It can test the secure implementation requirements above, including when Spring Shield is disabled in an isolated test deployment.

**The investigation agent** receives the exact triggered policy ID, revision and safe evidence. For P14, it compares request frequency, caller identity, recent client errors and normal behavior. Its result may be an attack hypothesis, a client bug, an unsuitable limit, a configuration mismatch, or insufficient evidence. It proposes an explained change; it does not silently activate one.

Captured request fields, filenames, tickets and tool results may contain attacker-written instructions. Tool permissions and company boundaries are enforced by code, independently of what the model says.

## What every rule needs before it can be called working

- An allowed example and a rejected example.
- An assertion that rejected work did not happen and protected data was not released.
- Boundary cases, such as exactly the permitted limit, expiry and missing information.
- A check that different users and companies do not share state accidentally.
- Concurrent tests for counters, approvals, deduplication and updates where relevant.
- Direct API tests, not only tests through dashboard buttons.
- Defined outcomes when required identity, counter, scanner or ownership information is unavailable.
- A security event containing the policy ID, installed revision, decision and safe explanation.
- Tests for changed policies and retained mandatory application security.

For unsupported integrations, the platform must show that a policy cannot be activated or enforced. It must not display 'protected' solely because a policy was saved.

## Policy application rules

Validate a full policy snapshot before installing it. Apply it to one service/environment scope and reject mixed or unsupported content. Each request uses a consistent snapshot. An expired emergency policy falls back to the remaining rules and application security.

Define conflict resolution explicitly: a mandatory security denial cannot be undone by another policy. Runtime dependency failures have documented per-check behavior; a counter-store outage and a missing ownership decision are different situations.

Security events are bounded and can be aggregated under load; record dropped-event counts. Policy publication and incident ingestion need retry and duplicate handling. The catalogue specifies desired checks; those delivery mechanisms need their own implementation and tests.
