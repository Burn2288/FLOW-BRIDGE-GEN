# HISTORICAL d4ed430 WAVE03 artifact; not corrected-contract or real-protocol evidence.
"""Abstract serialized state model ONLY. No crypto, HTTP, DB, bot or runtime imports.

actor is a verified HMAC claim or an authenticated Bot API sender supplied by the
model's environment. owned_keys is an oracle for possession, NOT a verifier.
An authenticated actor who deliberately submits an attacker's code authorizes
that transaction: the model does not assume it can infer human intention.
"""
from dataclasses import dataclass

ORIGINS = {'user': 'https://flowgen.jcmir.ru', 'admin': 'https://admin.flowgen.jcmir.ru'}


class Denied(ValueError):
    pass


@dataclass
class Pending:
    actor: str
    key: str
    scope: str
    origin: str
    code: str
    epoch: int
    expires: int
    purpose: str
    state: str = 'ISSUED'


@dataclass
class Credential:
    actor: str
    key: str
    scope: str
    epoch: int
    active: bool = True


@dataclass(frozen=True)
class FinalReceipt:
    intent: tuple
    credential: str
    activated_epoch: int


class Model:
    def __init__(self):
        self.now = 0
        self.pending = {}
        self.credentials = {}
        self.receipts = {}
        self.epochs = {}
        self.admitted = {'C', 'D', 'A', 'B'}
        self.admins = {'A', 'B'}
        self.updates = {}
        self.nonces = {}
        self.consumed_proofs = set()
        self.sessions = {}

    def epoch(self, actor, scope):
        return self.epochs.get((actor, scope), 0)

    def authorized(self, actor, scope):
        if scope not in ORIGINS or actor not in self.admitted or (scope == 'admin' and actor not in self.admins):
            raise Denied('authority')

    def _pending(self, tx):
        p = self.pending[tx]
        self.authorized(p.actor, p.scope)
        if self.now >= p.expires or p.epoch != self.epoch(p.actor, p.scope):
            raise Denied('expired-or-epoch')
        return p

    def begin(self, tx, actor, key, scope, origin, code, *, purpose='enroll'):
        self.authorized(actor, scope)
        if tx in self.pending or origin != ORIGINS[scope] or purpose not in ('enroll', 'recover'):
            raise Denied('immutable-tuple')
        if any(p.code == code for p in self.pending.values()):
            raise Denied('code-collision')
        self.pending[tx] = Pending(actor, key, scope, origin, code, self.epoch(actor, scope), self.now + 300, purpose)

    def prepare(self, tx, owned_keys):
        p = self._pending(tx)
        if p.state != 'ISSUED' or p.key not in owned_keys:
            raise Denied('candidate-pop')
        p.state = 'WAIT_CONFIRM'

    def confirm(self, actor, scope, code, update, *, purpose='enroll', trusted_private=True):
        intent = (actor, scope, code, purpose)
        if not trusted_private:
            raise Denied('untrusted-update')
        if update in self.updates:
            if self.updates[update] != intent:
                raise Denied('update-rebinding')
            return  # Same authenticated update receipt has no new effects.
        candidates = [p for p in self.pending.values() if p.code == code]
        if len(candidates) != 1:
            raise Denied('unknown-code')
        p = candidates[0]
        if p.actor != actor or p.scope != scope or p.purpose != purpose:
            raise Denied('actor-scope-purpose')
        self._pending(next(tx for tx, value in self.pending.items() if value is p))
        if p.state != 'WAIT_CONFIRM':
            raise Denied('confirmation-state')
        p.state = 'CONFIRMED'
        self.updates[update] = intent

    def activate(self, tx, owned_keys, fresh_actor):
        # Completed receipts are checked against their activated/current epoch,
        # never the pending transaction's captured old epoch or old deadline.
        if tx in self.receipts:
            receipt = self.receipts[tx]
            p = self.pending[tx]
            c = self.credentials[receipt.credential]
            self.authorized(c.actor, c.scope)
            if (self._intent(p) != receipt.intent or fresh_actor != c.actor
                    or c.key not in owned_keys or not c.active
                    or c.epoch != receipt.activated_epoch
                    or c.epoch != self.epoch(c.actor, c.scope)):
                raise Denied('completed-receipt-binding')
            return receipt
        p = self._pending(tx)
        if p.state != 'CONFIRMED' or p.key not in owned_keys or fresh_actor != p.actor:
            raise Denied('activation')
        if p.purpose == 'recover':
            self.revoke_scope(p.actor, p.scope)
        epoch = self.epoch(p.actor, p.scope)
        self.credentials[tx] = Credential(p.actor, p.key, p.scope, epoch)
        p.state = 'ACTIVE'
        receipt = FinalReceipt(self._intent(p), tx, epoch)
        self.receipts[tx] = receipt
        return receipt

    @staticmethod
    def _intent(p):
        # Symbolic immutable intent, not a crypto transcript serializer.
        return (p.actor, p.key, p.scope, p.origin, p.code, p.epoch, p.expires, p.purpose)

    def revoke_scope(self, actor, scope):
        self.epochs[actor, scope] = self.epoch(actor, scope) + 1
        for c in self.credentials.values():
            if (c.actor, c.scope) == (actor, scope):
                c.active = False

    def challenge(self, nonce, credential, digest):
        if credential not in self.credentials:
            raise Denied('unknown-credential')
        if nonce in self.nonces:
            raise Denied('nonce-reuse')
        c = self.credentials[credential]
        self.nonces[nonce] = (credential, digest, c.epoch, self.now + 60, False)

    def login(self, credential, actor, owned_keys, scope, origin, proof, nonce, digest, *, fresh=True):
        if credential not in self.credentials or nonce not in self.nonces:
            raise Denied('unknown-credential-or-nonce')
        c = self.credentials[credential]
        self.authorized(actor, scope)
        if (not fresh or not c.active or c.actor != actor or c.key not in owned_keys
                or c.scope != scope or origin != ORIGINS[scope] or c.epoch != self.epoch(actor, scope)):
            raise Denied('login-binding')
        expected = self.nonces[nonce]
        if expected != (credential, digest, c.epoch, expected[3], False) or self.now >= expected[3]:
            raise Denied('nonce-binding-or-replay')
        if proof in self.consumed_proofs:
            raise Denied('proof-replay')
        # One atomic transition after all checks: failures consume nothing.
        self.nonces[nonce] = (*expected[:4], True)
        self.consumed_proofs.add(proof)
        session = f'session-{len(self.sessions)}'
        self.sessions[session] = (credential, actor, scope, c.epoch, self.now + 600)
        return session

    def resource(self, session, owned_keys):
        credential, actor, scope, epoch, expires = self.sessions[session]
        c = self.credentials[credential]
        self.authorized(actor, scope)
        if self.now >= expires or not c.active or c.key not in owned_keys or epoch != self.epoch(actor, scope):
            raise Denied('resource-binding')
        return actor

    def logout(self, session, *, scope='user', origin=None, well_formed=True):
        # API03 cleanup: well_formed is a grammar oracle, not a real token parser.
        if scope not in ORIGINS or (origin is not None and origin != ORIGINS[scope]):
            raise Denied('origin')
        if not well_formed:
            raise Denied('bearer-grammar')
        if session in self.sessions and self.sessions[session][2] == scope:
            value = self.sessions[session]
            self.sessions[session] = (*value[:4], min(value[4], self.now))
        return 204
