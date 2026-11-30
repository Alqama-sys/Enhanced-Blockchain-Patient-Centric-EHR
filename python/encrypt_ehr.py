
import os
import json
import base64
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Project directories
KEY_DIR = Path("keys")
DATA_DIR = Path("data")

KEY_FILE = KEY_DIR / "ehr_test.key"
ENCRYPTED_FILE = DATA_DIR / "record_001.enc"

# AES-256-GCM configuration
KEY_SIZE = 32
NONCE_SIZE = 12
AAD = b"PT068-EHR-v1"


def encrypt_ehr_record(record):
    # Generate a cryptographically secure random key
    key = AESGCM.generate_key(bit_length=256)

    # Generate a unique nonce
    nonce = os.urandom(NONCE_SIZE)

    # Convert record into JSON bytes
    plaintext = json.dumps(record).encode("utf-8")

    # Encrypt and authenticate the record
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, AAD)

    # Save the key separately
    KEY_DIR.mkdir(exist_ok=True)
    KEY_FILE.write_bytes(key)
    os.chmod(KEY_FILE, 0o600)

    # Store encryption metadata with ciphertext
    encrypted_data = {
        "algorithm": "AES-256-GCM",
        "nonce": base64.b64encode(nonce).decode("utf-8"),
        "aad": base64.b64encode(AAD).decode("utf-8"),
        "ciphertext": base64.b64encode(ciphertext).decode("utf-8")
    }

    DATA_DIR.mkdir(exist_ok=True)
    ENCRYPTED_FILE.write_text(
        json.dumps(encrypted_data, indent=4),
        encoding="utf-8"
    )

    print("EHR record encrypted successfully.")
    print("Encryption algorithm: AES-256-GCM")
    print("Key size:", len(key) * 8, "bits")
    print("Encrypted file:", ENCRYPTED_FILE)
    print("Encryption key saved separately:", KEY_FILE)

    return key, encrypted_data


def decrypt_ehr_record(key, encrypted_data):
    nonce = base64.b64decode(encrypted_data["nonce"])
    ciphertext = base64.b64decode(encrypted_data["ciphertext"])
    aad = base64.b64decode(encrypted_data["aad"])

    aesgcm = AESGCM(key)

    # Authentication is verified during decryption
    plaintext = aesgcm.decrypt(nonce, ciphertext, aad)

    return json.loads(plaintext.decode("utf-8"))


if __name__ == "__main__":

    # Synthetic test record - not real patient information
    ehr_record = {
        "record_id": "PT068-TEST-001",
        "patient_name": "Synthetic Patient",
        "age": 35,
        "diagnosis": "Sample diagnosis for testing",
        "doctor": "Synthetic Doctor",
        "record_type": "General Checkup"
    }

    key, encrypted_data = encrypt_ehr_record(ehr_record)

    # Decrypt and verify the record
    decrypted_record = decrypt_ehr_record(key, encrypted_data)

    if decrypted_record == ehr_record:
        print("\nSUCCESS: Encryption and decryption verified.")
    else:
        print("\nERROR: Record verification failed.")
