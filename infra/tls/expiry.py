"""Prints when a certificate stops being valid, in seconds since the epoch.

    python3 expiry.py /etc/tls/live/fullchain.pem
"""

import sys
from pathlib import Path

from cryptography import x509

certificate = x509.load_pem_x509_certificate(Path(sys.argv[1]).read_bytes())
print(int(certificate.not_valid_after_utc.timestamp()))
