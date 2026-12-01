"""Create a source-only submission archive without local data or environments."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parent.parent
ROOT_FILES=("README.md","rxconfig.py","requirements.txt","pyproject.toml","uv.lock",".gitignore",
            ".env.example","firebase.json","firestore.rules","firestore.indexes.json",
            "Dockerfile",".dockerignore","render.yaml")
SOURCE_DIRS=("bloomcart","assets","scripts","tests","docs","reflex.lock")

def package() -> Path:
    destination=ROOT/"dist"/"BloomCart-source.zip"
    destination.parent.mkdir(parents=True,exist_ok=True)
    sources=[ROOT/name for name in ROOT_FILES]
    for directory in SOURCE_DIRS:
        sources.extend(path for path in (ROOT/directory).rglob("*")
                       if path.is_file() and "__pycache__" not in path.parts
                       and path.suffix not in {".pyc",".pyo"})
    for source in sources:
        source.resolve().relative_to(ROOT)
        if not source.is_file():
            raise FileNotFoundError(source.name)
    with ZipFile(destination,"w",ZIP_DEFLATED) as archive:
        for source in sorted(sources):
            archive.write(source,"BloomCart/"+source.relative_to(ROOT).as_posix())
    print(f"Created {destination} ({len(sources)} source files).")
    return destination

if __name__=="__main__": package()
