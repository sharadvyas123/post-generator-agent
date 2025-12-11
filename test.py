import google.generativeai as genai

genai.configure(api_key="AIzaSyBnGw-pGWMUZl1TQNGmw_7cn0zM2ByfhTs")

models = genai.list_models()

with open("available_models_detailed.txt", "w") as f:
    for model in models:
        line = f"{model.name} | supported: {model.supported_generation_methods}\n"
        f.write(line)

print("Saved detailed list!")
