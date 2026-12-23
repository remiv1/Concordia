"""Vérifie l'échantillonnage de fichiers pour la création assistée."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.parametrize(
    ("extension", "total", "expected"),
    [("csv", 1, 1), ("csv", 14, 14), ("csv", 15, 15), ("csv", 150, 15),
     ("csv", 151, 16), ("csv", 2001, 201), ("json", 2001, 201)],
)
def test_echantillon_reparti_sur_tout_le_fichier(
    extension: str, total: int, expected: int,
) -> None:
    """Les seuils et la répartition utilisent la totalité des lignes."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js est nécessaire pour tester l'échantillonnage du navigateur.")
    module = Path(__file__).parents[2] / "src/ui/api_ui/static/file-preview.js"
    script = """
import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
const [path, extension, sizeText, countText] = process.argv.slice(1);
const source = await readFile(path, "utf8");
const { sampleFile } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const size = Number(sizeText), count = Number(countText);
const rows = Array.from({length: size}, (_, index) => ({numero: String(index)}));
const text = extension === "csv"
  ? "numero\\n" + rows.map(row => row.numero).join("\\n")
  : JSON.stringify(rows);
const file = { name: `exemple.${extension}`, type: "",
  arrayBuffer: async () => new TextEncoder().encode(text).buffer };
const sample = await sampleFile(file);
assert.equal(sample.total, size);
assert.equal(sample.rows.length, count);
assert.equal(sample.rows[0].numero, "0");
assert.equal(sample.rows.at(-1).numero, String(size - 1));
for (let index = 0; index < count; index += 1) {
  const expected = count === 1 ? 0 : Math.floor(index * (size - 1) / (count - 1));
  assert.equal(sample.rows[index].numero, String(expected));
}
"""
    subprocess.run(
        [
            node,
            "--input-type=module",
            "-e",
            script,
            str(module),
            extension,
            str(total),
            str(expected)
        ],
        check=True, capture_output=True, text=True,
    )


def test_echantillon_csv_gere_delimiteurs_et_retours_cites() -> None:
    """Les séparateurs et retours à la ligne cités ne modifient pas le nombre de lignes."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js est nécessaire pour tester l'échantillonnage du navigateur.")
    module = Path(__file__).parents[2] / "src/ui/api_ui/static/file-preview.js"
    script = """
import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";
const source = await readFile(process.argv[1], "utf8");
const { sampleFile } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const text = '"cle;avec;separateurs",valeur\\n' +
  Array.from({length: 16}, (_, index) => `"texte\\n${index}",${index}`).join("\\n");
const file = { name: "exemple.csv", type: "",
  arrayBuffer: async () => new TextEncoder().encode(text).buffer };
const sample = await sampleFile(file);
assert.equal(sample.total, 16);
assert.equal(sample.rows.length, 15);
assert.equal(sample.rows.at(-1)["cle;avec;separateurs"], "texte\\n15");
assert.equal(sample.rows.at(-1).valeur, "15");
"""
    subprocess.run(
        [node, "--input-type=module", "-e", script, str(module)],
        check=True, capture_output=True, text=True,
    )
