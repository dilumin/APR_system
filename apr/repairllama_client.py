from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import re
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from .prompt_builder import SYSTEM_PROMPT


@dataclass
class RepairLLaMAConfig:
    # HF ID of the base model
    base_model: str = "codellama/CodeLlama-7b-hf"
    # Local path to the adapter you downloaded on the server
    adapter: str = "/home/cse_g3/Documents/FYP/APR_new/repairllama/repairllama_model"
    max_new_tokens: int = 512
    temperature: float = 0.7
    top_p: float = 0.95
    debug: bool = False


class RepairLLaMAClient:
    def __init__(self, cfg: RepairLLaMAConfig):
        # Load tokenizer from base model
        self.tokenizer = AutoTokenizer.from_pretrained(cfg.base_model)
        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token

        # Load base model (8-bit to save memory)
        self.model = AutoModelForCausalLM.from_pretrained(
            cfg.base_model,
            device_map="auto",
            load_in_8bit=True,
        )

        # Attach LoRA adapter
        self.model = PeftModel.from_pretrained(self.model, cfg.adapter)
        self.model.eval()

        self.generation_kwargs = dict(
            max_new_tokens=cfg.max_new_tokens,
            temperature=cfg.temperature,
            top_p=cfg.top_p,
            do_sample=True,
            pad_token_id=self.tokenizer.pad_token_id,
            eos_token_id=self.tokenizer.eos_token_id,
        )
        self.debug = cfg.debug

    def _parse_patches(self, content: str, k: int) -> List[str]:
        parts: List[str] = []
        current: List[str] = []
        in_diff = False

        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith("```"):
                if in_diff:
                    in_diff = False
                    if current:
                        parts.append("\n".join(current).strip())
                        current = []
                else:
                    if "diff" in stripped:
                        in_diff = True
                continue

            if in_diff:
                current.append(line)

        if current:
            parts.append("\n".join(current).strip())

        if not parts and content.strip():
            parts = [content.strip()]

        return [p for p in parts if p.strip()][:k]

    def _parse_fixed_file(self, content: str) -> Optional[str]:
        content = content.replace("</s>", "").strip()
        m = re.search(r"<fixed-file>\s*(.*?)\s*</fixed-file>", content, re.DOTALL)
        if m:
            return m.group(1).strip()
        return None

    def generate_patches(self, user_prompt: str, k: int) -> List[str]:
        # Combine system + user prompt
        prompt = SYSTEM_PROMPT + "\n\n" + user_prompt
        if self.debug:
            print("[APR][DEBUG] RepairLLaMA prompt:")
            print(prompt)

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=2048,
        ).to(self.model.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                **self.generation_kwargs,
            )

        # Optional: strip the prompt from the output so we only keep new tokens
        gen_ids = outputs[0, inputs["input_ids"].shape[1] :]
        text = self.tokenizer.decode(gen_ids, skip_special_tokens=True)
        if self.debug:
            print("[APR][DEBUG] RepairLLaMA raw response:")
            print(text)

        return self._parse_patches(text, k)

    def generate_fixed_file(self, user_prompt: str) -> Optional[str]:
        prompt = SYSTEM_PROMPT + "\n\n" + user_prompt
        if self.debug:
            print("[APR][DEBUG] RepairLLaMA prompt:")
            print(prompt)

        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=2048,
        ).to(self.model.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,
                **self.generation_kwargs,
            )

        gen_ids = outputs[0, inputs["input_ids"].shape[1] :]
        text = self.tokenizer.decode(gen_ids, skip_special_tokens=True)
        if self.debug:
            print("[APR][DEBUG] RepairLLaMA raw response:")
            print(text)

        return self._parse_fixed_file(text)
