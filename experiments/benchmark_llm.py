import argparse
import time
import json
import ollama
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
from pathlib import Path
import numpy as np
from tqdm import tqdm
from datetime import datetime

# Configuration
DEFAULT_MODEL = "llama3:latest"  # Default model to test
OUTPUT_DIR = Path("experiments/plots")
LOG_DIR = Path("experiments/logs")

# Test Prompts of varying complexity
PROMPTS = [
    {"type": "Simple", "text": "What is the capital of France?"},
    {"type": "Simple", "text": "What is 2 + 2?"},
    {"type": "Creative", "text": "Write a haiku about a robot dreaming of butterflies."},
    {"type": "Creative", "text": "Describe the taste of a color to someone who is blind."},
    {"type": "Reasoning", "text": "If I have 3 apples and eat one, how many do I have left? Explain your reasoning step by step."},
    {"type": "Reasoning", "text": "A bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. How much does the ball cost?"},
    {"type": "Coding", "text": "Write a Python function to calculate the Fibonacci sequence up to n."},
    {"type": "Coding", "text": "Explain the difference between TCP and UDP in networking."},
    {"type": "Long Context", "text": "Summarize the following text: " + "The quick brown fox jumps over the lazy dog. " * 50},
    {"type": "Long Context", "text": "Write a short story about a time traveler who goes back to ancient Rome but forgets their language translation device."}
]

def run_benchmark(model_name, num_runs=1, output_file=None):
    """Runs the benchmark pipeline."""
    print(f"Starting benchmark for model: {model_name}")
    print(f"Total prompts: {len(PROMPTS)}")
    print(f"Runs per prompt: {num_runs}")
    
    results = []
    
    # ensure directories exist
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    for run_idx in range(num_runs):
        print(f"\n--- Run {run_idx + 1}/{num_runs} ---")
        for prompt_data in tqdm(PROMPTS, desc="Processing Prompts"):
            prompt_type = prompt_data["type"]
            prompt_text = prompt_data["text"]
            
            # --- BENCHMARK SINGLE REQUEST ---
            start_time = time.perf_counter()
            first_token_time = None
            response_text = ""
            
            try:
                # Use streaming to catch TTFT
                stream_start = time.perf_counter()
                stream = ollama.chat(
                    model=model_name,
                    messages=[{'role': 'user', 'content': prompt_text}],
                    stream=True,
                )
                
                input_tokens = 0
                output_tokens = 0
                
                for chunk in stream:
                    if first_token_time is None:
                        first_token_time = time.perf_counter()
                    
                    # Handle both object (newer ollama) and dict formats
                    content = ""
                    # Check for object access first (e.g. chunk.message.content)
                    if hasattr(chunk, 'message') and hasattr(chunk.message, 'content'):
                        content = chunk.message.content
                    elif isinstance(chunk, dict) and 'message' in chunk:
                        content = chunk['message'].get('content', '')
                    
                    response_text += content
                    
                    # Capture stats from final chunk
                    is_done = False
                    if hasattr(chunk, 'done'):
                        is_done = chunk.done
                    elif isinstance(chunk, dict):
                        is_done = chunk.get('done', False)
                    
                    if is_done:
                        if hasattr(chunk, 'prompt_eval_count'):
                            input_tokens = chunk.prompt_eval_count
                        elif isinstance(chunk, dict):
                            input_tokens = chunk.get('prompt_eval_count', 0)
                            
                        if hasattr(chunk, 'eval_count'):
                            output_tokens = chunk.eval_count
                        elif isinstance(chunk, dict):
                            output_tokens = chunk.get('eval_count', 0)
                
                end_time = time.perf_counter()
                
                # Fallback if metrics were missing
                if input_tokens == 0: input_tokens = len(prompt_text.split()) * 1.3
                if output_tokens == 0: output_tokens = len(response_text.split()) * 1.3
                
                # --- CALCULATE METRICS ---
                total_duration = end_time - start_time
                ttft = (first_token_time - start_time) if first_token_time else total_duration
                
                tokens_per_second = output_tokens / (total_duration - ttft) if total_duration > ttft else output_tokens / total_duration
                
                results.append({
                    "timestamp": datetime.now().isoformat(),
                    "model": model_name,
                    "type": prompt_type,
                    "prompt_len": len(prompt_text),
                    "input_tokens_est": input_tokens,
                    "output_tokens_est": output_tokens,
                    "ttft_sec": ttft,
                    "total_duration_sec": total_duration,
                    "tokens_per_sec": tokens_per_second,
                    "run_idx": run_idx
                })
                
            except Exception as e:
                print(f"Error executing prompt: {e}")
                
    # Save Results
    if output_file:
        save_path = LOG_DIR / output_file
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = LOG_DIR / f"benchmark_results_{timestamp}.json"
        
    with open(save_path, 'w') as f:
        json.dump(results, f, indent=2)
        
    print(f"\nBenchmark complete. Data saved to {save_path}")
    return pd.DataFrame(results)

def plot_results(df):
    """Generates plots from the benchmark dataframe."""
    sns.set_theme(style="whitegrid")
    
    # 1. Latency Distribution
    plt.figure(figsize=(10, 6))
    use_kde = len(df) > 1
    sns.histplot(data=df, x="ttft_sec", hue="type", kde=use_kde, bins=20, palette="viridis")
    plt.title("Time to First Token (TTFT) Distribution")
    plt.xlabel("Seconds")
    plt.ylabel("Count")
    plt.savefig(OUTPUT_DIR / "llm_ttft_distribution.png", bbox_inches='tight')
    plt.close()
    
    # 2. Throughput by Type
    plt.figure(figsize=(12, 6))
    sns.boxplot(data=df, x="type", y="tokens_per_sec", palette="Set2")
    plt.title("Generation Throughput (Tokens/Sec) by Task Type")
    plt.ylabel("Tokens / Second")
    plt.xlabel("Task Type")
    plt.savefig(OUTPUT_DIR / "llm_throughput_by_type.png", bbox_inches='tight')
    plt.close()
    
    # 3. Total Duration vs Output Length
    plt.figure(figsize=(10, 6))
    sns.scatterplot(data=df, x="output_tokens_est", y="total_duration_sec", hue="type", style="type", s=100)
    plt.title("Total Generation Time vs Output Length")
    plt.xlabel("Estimated Output Tokens")
    plt.ylabel("Total Duration (s)")
    plt.grid(True, alpha=0.3)
    plt.savefig(OUTPUT_DIR / "llm_duration_vs_length.png", bbox_inches='tight')
    plt.close()

    print(f"Plots saved to {OUTPUT_DIR}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark LLM performance")
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL, help="Ollama model to test")
    parser.add_argument("--runs", type=int, default=1, help="Number of times to run each prompt")
    parser.add_argument("--test", action="store_true", help="Run a quick test with 1 prompt")
    
    args = parser.parse_args()
    
    if args.test:
        print("Running in TEST mode (1 prompt)...")
        PROMPTS = [{"type": "Test", "text": "Say hello world."}]
        args.runs = 1
        
    df = run_benchmark(args.model, args.runs)
    
    if not df.empty:
        plot_results(df)
    else:
        print("No results to plot.")
