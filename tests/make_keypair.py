"""
Creates a key pair for the Snowflake test user.
The PRIVATE key (encrypted with a passphrase you type) is saved to C:\\Users\\<you>\\.snowflake\\
which is OUTSIDE this repository. Only the PUBLIC key is printed; paste it into Snowsight.
Never share or paste the private key or the passphrase anywhere.
"""
import getpass
import os
import sys
from pathlib import Path

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
except ImportError:
    sys.exit("Run first:  pip install cryptography")

out_dir = Path(os.environ.get("PLAYBOOK_KEY_DIR", Path.home() / ".snowflake"))
out_dir.mkdir(parents=True, exist_ok=True)
key_path = out_dir / "playbook_key.p8"
if key_path.exists():
    sys.exit(f"{key_path} already exists. Delete it first if you want a new key.")

passphrase = getpass.getpass("Choose a passphrase for the private key: ")
if len(passphrase) < 8:
    sys.exit("Use at least 8 characters.")

key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
key_path.write_bytes(key.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.BestAvailableEncryption(passphrase.encode()),
))
pub = key.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
).decode()
body = "".join(l for l in pub.splitlines() if "KEY" not in l)

print(f"\nPrivate key saved to: {key_path}")
print("\nPUBLIC key (paste into the ALTER USER line in Snowsight):\n")
print(body)
print("\nAdd these lines to C:\\Users\\<you>\\.playbook.env :")
print(f"SNOWFLAKE_PRIVATE_KEY_FILE={key_path}")
print("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE=<the passphrase you chose>")
