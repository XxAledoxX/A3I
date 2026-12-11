"""Autoridad propia (CA) y certificado del servidor MariaDB para TLS (RF-016).

Lo usan db/generar_certificados.sh y instalar.py. Necesita la librería cryptography
(está en requirements.txt), así que no hace falta openssl. Los deja en db/certificados/,
que no se sube. Uso: python db/certificados.py [carpeta]
"""

import ipaddress
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "db" / "certificados"
DIAS = 825
BITS = 3072

MENSAJE_SIN_CRYPTOGRAPHY = ("Falta la librería cryptography: crea el .venv e instala "
                            "requirements.txt (o lanza el instalador).")


class ErrorCertificados(Exception):
    pass


def _clave():
    from cryptography.hazmat.primitives.asymmetric import rsa
    return rsa.generate_private_key(public_exponent=65537, key_size=BITS)


def _nombre(texto: str):
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, texto)])


def _base(sujeto, emisor, clave_publica, dias: int):
    from cryptography import x509
    ahora = datetime.now(timezone.utc)
    return (x509.CertificateBuilder()
            .subject_name(sujeto).issuer_name(emisor).public_key(clave_publica)
            .serial_number(x509.random_serial_number())
            .not_valid_before(ahora).not_valid_after(ahora + timedelta(days=dias))
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(clave_publica),
                           critical=False))


def _uso(**marcas):
    from cryptography import x509
    campos = ("digital_signature", "content_commitment", "key_encipherment",
              "data_encipherment", "key_agreement", "key_cert_sign", "crl_sign",
              "encipher_only", "decipher_only")
    return x509.KeyUsage(**{campo: marcas.get(campo, False) for campo in campos})


def _guardar(ruta: Path, datos: bytes, modo: int) -> None:
    ruta.write_bytes(datos)
    os.chmod(ruta, modo)


def generar(carpeta: Path = CARPETA, dias: int = DIAS) -> None:
    """Crea ca.pem, ca-key.pem, servidor.pem y servidor-key.pem y comprueba la cadena."""
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.x509.oid import ExtendedKeyUsageOID
    except ImportError as error:
        raise ErrorCertificados(MENSAJE_SIN_CRYPTOGRAPHY) from error

    if (carpeta / "ca.pem").exists():
        raise ErrorCertificados(
            f"Ya hay certificados en {carpeta}. Si quieres otros, borra la carpeta antes.")
    carpeta.mkdir(parents=True, exist_ok=True)
    os.chmod(carpeta, 0o700)

    # Autoridad propia: firma el certificado del servidor y la app confía en ella
    clave_ca = _clave()
    nombre_ca = _nombre("A3I CA local")
    ca = (_base(nombre_ca, nombre_ca, clave_ca.public_key(), dias)
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(_uso(key_cert_sign=True, crl_sign=True), critical=True)
          .sign(clave_ca, hashes.SHA256()))

    # Certificado del servidor, válido para localhost y 127.0.0.1
    clave_servidor = _clave()
    servidor = (_base(_nombre("localhost"), nombre_ca, clave_servidor.public_key(), dias)
                .add_extension(x509.SubjectAlternativeName([
                    x509.DNSName("localhost"),
                    x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(_uso(digital_signature=True, key_encipherment=True),
                               critical=True)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
                               critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
                    clave_ca.public_key()), critical=False)
                .sign(clave_ca, hashes.SHA256()))

    def pem_clave(clave) -> bytes:
        return clave.private_bytes(serialization.Encoding.PEM,
                                   serialization.PrivateFormat.PKCS8,
                                   serialization.NoEncryption())

    # Las claves solo las puede leer su dueño
    _guardar(carpeta / "ca-key.pem", pem_clave(clave_ca), 0o600)
    _guardar(carpeta / "servidor-key.pem", pem_clave(clave_servidor), 0o600)
    _guardar(carpeta / "ca.pem", ca.public_bytes(serialization.Encoding.PEM), 0o644)
    _guardar(carpeta / "servidor.pem", servidor.public_bytes(serialization.Encoding.PEM),
             0o644)

    comprobar(carpeta)


def comprobar(carpeta: Path = CARPETA) -> None:
    """Que servidor.pem lo firma ca.pem; si no, ErrorCertificados."""
    from cryptography import x509
    ca = x509.load_pem_x509_certificate((carpeta / "ca.pem").read_bytes())
    servidor = x509.load_pem_x509_certificate((carpeta / "servidor.pem").read_bytes())
    try:
        servidor.verify_directly_issued_by(ca)
    except (ValueError, TypeError) as error:
        raise ErrorCertificados("servidor.pem no lo firma ca.pem") from error


def main(argumentos: list[str]) -> int:
    carpeta = Path(argumentos[0]).resolve() if argumentos else CARPETA
    try:
        generar(carpeta)
    except ErrorCertificados as error:
        print(error, file=sys.stderr)
        return 1
    print(f"servidor.pem: OK\n\nCertificados en {carpeta}\n"
          "Siguiente paso: configurar MariaDB (db/README.md, apartado «TLS»).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
