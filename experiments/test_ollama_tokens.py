import ollama

stream = ollama.chat(
    model='llama3:latest',
    messages=[{'role': 'user', 'content': 'hi'}],
    stream=True,
)

for chunk in stream:
    if chunk.get('done'):
        print("FINAL CHUNK KEYS:", chunk.keys())
        if 'eval_count' in chunk:
            print("Eval count:", chunk['eval_count'])
        if 'prompt_eval_count' in chunk:
            print("Prompt eval count:", chunk['prompt_eval_count'])
