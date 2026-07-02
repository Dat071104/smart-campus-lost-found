# Phase 11D Artifact Guard Proof

This document provides proof that the repository does not contain or track any forbidden model weights, adapters, training checkpoints, caches, or large dataset files.

---

## 1. Compliance Statement

To maintain strict repository hygiene and prevent unauthorized code/data leakage:
- No weights, safetensors, model adapters, checkpoints, or Ollama cache files are allowed within the repository boundaries.
- All external QLoRA experiment results are stored outside the repository and documented as text reports only.

---

## 2. Guard Commands and Output

The following audit commands were run against the workspace root `D:\Project cua Dat\Campus_Lost&Found\` to verify clean status:

### Command 1: Checked Tracked Files
- **Command**:
  ```powershell
  git ls-files | Select-String -Pattern '(gguf|safetensors|adapter|checkpoint|lora|qlora|\.bin|\.pt|\.pth|ollama|cache|\.arrow|\.parquet)$'
  ```
- **Output**:
  *(Empty)* - No matching tracked files.

### Command 2: Checked Untracked / Modified Files
- **Command**:
  ```powershell
  git status --short | Select-String -Pattern '(gguf|safetensors|adapter|checkpoint|lora|qlora|\.bin|\.pt|\.pth|ollama|cache|\.arrow|\.parquet)$'
  ```
- **Output**:
  *(Empty)* - No matching untracked/modified files.

---

## 3. Net Result

**Artifact Guard Status: ✅ PASS**

No forbidden file types are present in git staging, working directory tracking, or index.
