# Product decision required after WAVE02

`[Burn2288 #8 | MASTER #25 | AD-02] — Native launch trust and first use — FUNCTIONAL_TEST`.

Status: PROPOSED_FOR_OWNER_AND_INDEPENDENT_AUDITOR; no contract change authorized.

## Observed boundary

The owner supplied the real GEN and ADMIN named-app links. On the existing
Windows/Desktop account A, direct first launch of each named app displayed a
Telegram Launch confirmation. After those confirmations, the temporary research
reply controls automatically opened the correct named target and created standard
signed sessions with one reply tap. These observations cover an already consenting
protected owner on one client. They do not prove first-use one-click, other actors,
mobile clients, or copied-proof resistance before first consumption.

The existing transaction guard permits only one consumption of a proof. It does
not distinguish the legitimate holder from an attacker presenting a copied valid
proof first. No cookie, URL nonce, unique consumption constraint or successful
same-proof race test is presented as independent holder binding.

## Concrete decision to review

Recommended next design scope: explicitly allow an additional, independently
confirmed first-device enrollment and device recovery step, while retaining one
reply tap on an already enrolled device. Require the independent auditor to review
the proposed enrollment channel, device-key proof of possession, first-presenter
attack, revocation and recovery before implementation. This is a proposed trust
and UX contract, not an implemented solution or a security waiver. A Telegram
Launch prompt alone does not establish the required holder binding.

If the frozen contract instead requires one action even on first use and forbids
any additional enrollment/recovery confirmation, retain the launch gate until a
reviewed mechanism meets both that UX and LX07. Do not silently relax LX07 or
replace it with post-consumption replay rejection. Per-login approval is another
contract change and is not authorized by this report.

## Work after a decision

Specify and independently review the chosen trust flow before protocol changes.
Then obtain actual actors B/C/D/E and required mobile clients for the executable
[qualification plan](QUALIFICATION_PLAN.md). Exercise copied proof before first
use, roles/revocation, stale controls, outage, data isolation and recovery on the
same qualified candidate. Keep code22/25, strict10/25 and native0/12 until their
actual acceptance criteria and independent review are satisfied.

The current temporary helper remains a bounded research facility. Its standard
target session path, signature/replay checks and current server authority remain
in force. The chief may complete authorized tests and evidence without waiting
for this product decision; a new authentication contract depends on that decision.
