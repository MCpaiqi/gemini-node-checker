The certificate and private key in this directory are public test fixtures for a
local TLS proxy. They identify only the reserved `my.ippure.test` hostname and are
never used by the application. Tests trust this certificate explicitly to verify
that pinning an IPv4 CONNECT target preserves Host, SNI and certificate checks.
No certificate-generation library is required to run the tests.
