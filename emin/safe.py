"""A single Safe signer. Co-sign the same typed SafeMessage on the device and remote signer."""
import json
import urllib.request
from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_utils import keccak, to_checksum_address
from .pair import WALLET_ORIGIN, wallet_origin
from .pay import typed, Direct

COSIGN = WALLET_ORIGIN + "/passkey/cosign"


def request_signature(body):
    wallet_origin()  # Check for obsolete deployment settings before sending an agent signature.
    req = urllib.request.Request(COSIGN,json.dumps(body).encode(),{"Content-Type":"application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct).open(req,timeout=8) as resp:
        return json.loads(resp.read(2048))["signature"]


class Safe:
    def __init__(self, record):
        if not isinstance(record, dict) or record.get("version") != 3:
            raise ValueError("Expected an AgentCosigner Safe v3 pairing")
        self.device = Account.from_key(record["key"])
        self.address = to_checksum_address(record["address"])
        self.cosigner = to_checksum_address(record["cosigner"])
        if (self.device.address.lower()!=record["device"]
                or len({self.cosigner,self.address,self.device.address})!=3):
            raise ValueError("Invalid device binding")

    def authorize(self, auth):
        if auth["from"]!=self.address:
            raise ValueError("Wrong payer")
        token = encode_typed_data(**typed(auth))
        inner = keccak(b"\x19"+token.version+token.header+token.body)
        message = encode_typed_data(domain_data={"chainId":8453,"verifyingContract":self.address},
            message_types={"SafeMessage":[{"name":"message","type":"bytes"}]},
            message_data={"message":inner})
        # Authorize exactly one SafeMessage. The co-signer checks this same signature.
        agent_signature = self.device.sign_message(message).signature.hex()
        remote = request_signature({"authorization":auth,"agent_signature":"0x"+agent_signature})
        if (not isinstance(remote,str) or not remote.startswith("0x") or len(remote)!=132
                or remote[-2:] not in ("1b","1c") or Account.recover_message(message,signature=remote)!=self.cosigner):
            raise ValueError("Incorrect Safe co-signature")
        signatures = {self.device.address.lower():agent_signature,
                      self.cosigner.lower():remote[2:]}
        return "0x"+"".join(signatures[k] for k in sorted(signatures))
