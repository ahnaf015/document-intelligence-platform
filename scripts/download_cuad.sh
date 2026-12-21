#!/usr/bin/env bash
# Download and verify the CUAD v1 dataset from Zenodo (the canonical source).
#
# CUAD = Contract Understanding Atticus Dataset, 510 commercial contracts with
# 13k+ expert annotations across 41 clause categories. License: CC BY 4.0.
#
# Idempotent: skips the download if the archive is already present and its md5 matches.
# The data lands in data/raw/ which is gitignored (re-downloadable; never committed).
set -euo pipefail

ZENODO_URL="https://zenodo.org/api/records/4595826/files/CUAD_v1.zip/content"
EXPECTED_MD5="c38f490a984420b8a62600db401fafd5"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW_DIR="${ROOT}/data/raw"
ZIP_PATH="${RAW_DIR}/CUAD_v1.zip"
EXTRACT_DIR="${RAW_DIR}/CUAD_v1"

mkdir -p "${RAW_DIR}"

verify_md5() {
  echo "${EXPECTED_MD5}  ${ZIP_PATH}" | md5sum --check --status
}

if [[ -f "${ZIP_PATH}" ]] && verify_md5; then
  echo "[cuad] archive already present and md5 verified, skipping download."
else
  echo "[cuad] downloading CUAD_v1.zip (~106 MB) from Zenodo..."
  curl -fSL --retry 3 --progress-bar -o "${ZIP_PATH}" "${ZENODO_URL}"
  echo "[cuad] verifying md5..."
  verify_md5 && echo "[cuad] md5 OK (${EXPECTED_MD5})"
fi

if [[ ! -d "${EXTRACT_DIR}" ]]; then
  echo "[cuad] extracting..."
  unzip -q "${ZIP_PATH}" -d "${RAW_DIR}"
  echo "[cuad] extracted to ${EXTRACT_DIR}"
else
  echo "[cuad] already extracted at ${EXTRACT_DIR}, skipping."
fi

echo "[cuad] done."
