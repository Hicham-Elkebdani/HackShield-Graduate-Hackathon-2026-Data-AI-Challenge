"""Install the official French Tesseract language data used by VeriClaim."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/fra.traineddata"
SHA256 = "ced037562e8c80c13122dece28dd477d399af80911a28791a66a63ac1e3445ca"


def main():
    directory = Path(__file__).resolve().parents[1] / "models/tessdata"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "fra.traineddata"
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == SHA256:
        print(f"OCR français disponible : {target}")
        return
    with urlopen(URL, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("Empreinte du modèle OCR français incorrecte.")
    with NamedTemporaryFile(dir=directory, delete=False) as temporary:
        temporary.write(data)
    Path(temporary.name).replace(target)
    print(f"OCR français installé : {target}")


if __name__ == "__main__":
    main()
