# -*- coding: utf-8 -*-
"""Text to Image API Service

Flask backend API for generating images from text prompts using Stable Diffusion XL.
"""

import torch
from diffusers import AutoPipelineForText2Image
from flask import Flask, request, jsonify
from PIL import Image
import io
import base64
import os

app = Flask(__name__)

# Global pipeline variable
pipeline = None

def initialize_pipeline():
    """Initialize the Stable Diffusion pipeline."""
    global pipeline
    
    if pipeline is not None:
        return pipeline
    
    print("Initializing pipeline...")
    try:
        pipeline = AutoPipelineForText2Image.from_pretrained(
            "stabilityai/stable-diffusion-xl-base-1.0",
            torch_dtype=torch.float16,
            variant="fp16"
        ).to("cuda")
        print("Pipeline loaded successfully on GPU!")
    except Exception as e:
        print(f"GPU Error: {e}")
        print("Trying CPU instead...")
        pipeline = AutoPipelineForText2Image.from_pretrained(
            "stabilityai/stable-diffusion-xl-base-1.0",
        ).to('cpu')
        print("Pipeline loaded on CPU!")
    
    return pipeline

def image_to_base64(image):
    """Convert PIL Image to base64 string."""
    buffered = io.BytesIO()
    image.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode('utf-8')
    return img_str

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "healthy", "pipeline_loaded": pipeline is not None})

@app.route('/generate', methods=['POST'])
def generate_images():
    """Generate images from text prompts.
    
    Expected JSON format:
    {
        "prompts": ["prompt 1", "prompt 2", ...],
        "num_inference_steps": 40,
        "guidance_scale": 9,
        "width": 1024,
        "height": 1024,
        "negative_prompt": "optional negative prompt"
    }
    """
    global pipeline
    
    if pipeline is None:
        pipeline = initialize_pipeline()
    
    try:
        data = request.get_json()
        
        if not data or 'prompts' not in data:
            return jsonify({"error": "Missing 'prompts' field in request body"}), 400
        
        prompts = data['prompts']
        if not isinstance(prompts, list) or len(prompts) == 0:
            return jsonify({"error": "'prompts' must be a non-empty list"}), 400
        
        # Get optional parameters with defaults
        num_inference_steps = data.get('num_inference_steps', 40)
        guidance_scale = data.get('guidance_scale', 9)
        width = data.get('width', 1024)
        height = data.get('height', 1024)
        negative_prompt = data.get('negative_prompt', (
            "blurry, low quality, distorted, ugly, bad anatomy, cartoon, anime, "
            "drawing, painting, unrealistic, watermark, signature, foreign language, "
            "gibberish, unreadable text, messy text, deformed hands, poorly drawn, "
            "amateur, childish, fantasy, fictional characters, simple background, "
            "empty, plain, confusing, cluttered, hard to read, unclear, abstract, "
            "pixelated, jpeg artifacts, worst quality, low quality, normal quality, "
            "illegible, scrambled text, symbols, emoji, foreign characters, "
            "dark background, low contrast, fuzzy, out of focus, "
            "complex patterns, busy background, overlapping text"
        ))
        
        generated_images = []
        
        for i, prompt in enumerate(prompts):
            print(f"Generating image {i+1}/{len(prompts)}...")
            
            try:
                # Determine device for generator
                device = "cuda" if torch.cuda.is_available() and pipeline.device.type == "cuda" else "cpu"
                
                image = pipeline(
                    prompt=prompt,
                    num_inference_steps=num_inference_steps,
                    guidance_scale=guidance_scale,
                    width=width,
                    height=height,
                    negative_prompt=negative_prompt,
                    generator=torch.Generator(device).manual_seed(42 + i)
                ).images[0]
                
                # Convert to base64
                img_base64 = image_to_base64(image)
                generated_images.append({
                    "index": i,
                    "prompt": prompt,
                    "image_base64": img_base64
                })
                
                print(f"Completed image {i+1}")
                
            except Exception as e:
                print(f"Error generating image {i+1}: {e}")
                generated_images.append({
                    "index": i,
                    "prompt": prompt,
                    "error": str(e)
                })
        
        return jsonify({
            "success": True,
            "images": generated_images,
            "total_generated": len([img for img in generated_images if "image_base64" in img])
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/', methods=['GET'])
def index():
    """Serve a simple web form for image generation."""
    return '''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Text to Image Generator</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                max-width: 800px;
                margin: 50px auto;
                padding: 20px;
                background-color: #f5f5f5;
            }
            .container {
                background-color: white;
                padding: 30px;
                border-radius: 10px;
                box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            }
            h1 {
                color: #333;
                text-align: center;
            }
            textarea {
                width: 100%;
                height: 150px;
                padding: 10px;
                margin: 10px 0;
                border: 1px solid #ddd;
                border-radius: 5px;
                font-size: 14px;
                resize: vertical;
            }
            button {
                background-color: #4CAF50;
                color: white;
                padding: 12px 30px;
                border: none;
                border-radius: 5px;
                cursor: pointer;
                font-size: 16px;
                width: 100%;
            }
            button:hover {
                background-color: #45a049;
            }
            button:disabled {
                background-color: #cccccc;
                cursor: not-allowed;
            }
            #loading {
                display: none;
                text-align: center;
                margin: 20px 0;
                color: #666;
            }
            #result {
                margin-top: 20px;
            }
            img {
                max-width: 100%;
                border-radius: 5px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.2);
            }
            .error {
                color: #d32f2f;
                padding: 10px;
                background-color: #ffebee;
                border-radius: 5px;
                margin: 10px 0;
            }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>🎨 Text to Image Generator</h1>
            <p style="text-align: center; color: #666;">Enter a prompt to generate an image using Stable Diffusion XL</p>
            
            <form id="imageForm">
                <label for="prompt"><strong>Enter your prompt:</strong></label>
                <textarea 
                    id="prompt" 
                    name="prompt" 
                    placeholder="Example: educational technical diagram: cybersecurity student learning Linux terminal basics, clear view of Ubuntu terminal..."
                    required
                ></textarea>
                
                <button type="submit" id="generateBtn">Generate Image</button>
            </form>
            
            <div id="loading">
                <p>⏳ Generating your image... This may take 1-2 minutes.</p>
            </div>
            
            <div id="result"></div>
        </div>

        <script>
            document.getElementById('imageForm').addEventListener('submit', async (e) => {
                e.preventDefault();
                
                const prompt = document.getElementById('prompt').value;
                const button = document.getElementById('generateBtn');
                const loading = document.getElementById('loading');
                const result = document.getElementById('result');
                
                // Clear previous results
                result.innerHTML = '';
                
                // Disable button and show loading
                button.disabled = true;
                button.textContent = 'Generating...';
                loading.style.display = 'block';
                
                try {
                    const response = await fetch('/generate', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({
                            prompts: [prompt],
                            num_inference_steps: 40,
                            guidance_scale: 9,
                            width: 1024,
                            height: 1024
                        })
                    });
                    
                    const data = await response.json();
                    
                    if (data.success && data.images.length > 0 && data.images[0].image_base64) {
                        const imgData = data.images[0];
                        result.innerHTML = `
                            <h3>✅ Generated Image:</h3>
                            <img src="data:image/png;base64,${imgData.image_base64}" alt="Generated image">
                            <p style="margin-top: 10px; color: #666; font-size: 14px;">
                                <strong>Prompt:</strong> ${imgData.prompt}
                            </p>
                        `;
                    } else if (data.images[0].error) {
                        result.innerHTML = `<div class="error">❌ Error: ${data.images[0].error}</div>`;
                    } else {
                        result.innerHTML = '<div class="error">❌ Failed to generate image</div>';
                    }
                } catch (error) {
                    result.innerHTML = `<div class="error">❌ Error: ${error.message}</div>`;
                } finally {
                    // Re-enable button and hide loading
                    button.disabled = false;
                    button.textContent = 'Generate Image';
                    loading.style.display = 'none';
                }
            });
        </script>
    </body>
    </html>
    '''

if __name__ == '__main__':
    # Initialize pipeline on startup
    initialize_pipeline()
    
    # Get port from environment variable (Cloud Run sets this)
    port = int(os.environ.get('PORT', 8080))
    
    # Run Flask app
    app.run(host='0.0.0.0', port=port, debug=False)