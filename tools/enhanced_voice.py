#!/usr/bin/env python3
"""
Enhanced Voice System with Multiple TTS Options
Supports pyttsx3, gTTS, edge-tts, and more
"""

import os
import tempfile
import threading
import time
from pathlib import Path

# Global voice settings
_voice_settings = {
    "provider": "pyttsx3",  # pyttsx3, gtts, edge, azure
    "voice_id": 0,
    "rate": 200,
    "volume": 0.8,
    "language": "en"
}

def list_available_voices_enhanced():
    """List voices from all available providers."""
    voices = {}
    
    # 1. pyttsx3 voices (system voices)
    try:
        import pyttsx3
        engine = pyttsx3.init()
        pyttsx3_voices = engine.getProperty('voices')
        if pyttsx3_voices:
            voices["pyttsx3"] = []
            for i, voice in enumerate(pyttsx3_voices):
                voices["pyttsx3"].append({
                    "id": i,
                    "name": voice.name,
                    "language": voice.languages[0] if voice.languages else "Unknown",
                    "gender": getattr(voice, 'gender', 'Unknown')
                })
        engine.stop()
    except Exception as e:
        voices["pyttsx3"] = f"Error: {e}"
    
    # 2. Edge TTS voices (Microsoft neural voices) - Simplified
    try:
        import edge_tts
        # Use a predefined list of popular Edge TTS voices
        voices["edge-tts"] = [
            {"name": "en-US-AriaNeural", "language": "en-US", "gender": "Female", "provider": "edge"},
            {"name": "en-US-GuyNeural", "language": "en-US", "gender": "Male", "provider": "edge"},
            {"name": "en-US-JennyNeural", "language": "en-US", "gender": "Female", "provider": "edge"},
            {"name": "en-US-DavisNeural", "language": "en-US", "gender": "Male", "provider": "edge"},
            {"name": "en-GB-SoniaNeural", "language": "en-GB", "gender": "Female", "provider": "edge"},
            {"name": "en-GB-RyanNeural", "language": "en-GB", "gender": "Male", "provider": "edge"},
            {"name": "es-ES-ElviraNeural", "language": "es-ES", "gender": "Female", "provider": "edge"},
            {"name": "es-ES-AlvaroNeural", "language": "es-ES", "gender": "Male", "provider": "edge"},
            {"name": "fr-FR-DeniseNeural", "language": "fr-FR", "gender": "Female", "provider": "edge"},
            {"name": "de-DE-KatjaNeural", "language": "de-DE", "gender": "Female", "provider": "edge"}
        ]
    except ImportError:
        voices["edge-tts"] = "Not installed (pip install edge-tts)"
    except Exception as e:
        voices["edge-tts"] = f"Error: {e}"
    
    # 3. Google TTS voices
    try:
        from gtts import gTTS
        voices["gtts"] = [
            {"name": "English (US)", "language": "en-us", "provider": "gtts"},
            {"name": "English (UK)", "language": "en-gb", "provider": "gtts"},
            {"name": "Spanish", "language": "es", "provider": "gtts"},
            {"name": "French", "language": "fr", "provider": "gtts"},
            {"name": "German", "language": "de", "provider": "gtts"},
            {"name": "Italian", "language": "it", "provider": "gtts"},
            {"name": "Portuguese", "language": "pt", "provider": "gtts"},
            {"name": "Japanese", "language": "ja", "provider": "gtts"},
            {"name": "Chinese", "language": "zh", "provider": "gtts"},
            {"name": "Korean", "language": "ko", "provider": "gtts"}
        ]
    except ImportError:
        voices["gtts"] = "Not installed (pip install gtts)"
    except Exception as e:
        voices["gtts"] = f"Error: {e}"
    
    return voices

def speak_with_pyttsx3(text, voice_id=0, rate=200, volume=0.8):
    """Speak using pyttsx3 (system voices)."""
    try:
        import pyttsx3
        engine = pyttsx3.init()
        
        # Set properties
        engine.setProperty('rate', rate)
        engine.setProperty('volume', volume)
        
        # Set voice
        voices = engine.getProperty('voices')
        if voices and 0 <= voice_id < len(voices):
            engine.setProperty('voice', voices[voice_id].id)
        
        engine.say(text)
        engine.runAndWait()
        engine.stop()
        return "Success"
    except Exception as e:
        return f"Error: {e}"

def speak_with_gtts(text, language="en", slow=False):
    """Speak using Google Text-to-Speech."""
    try:
        from gtts import gTTS
        import tempfile
        import subprocess
        import os
        
        # Create TTS
        tts = gTTS(text=text, lang=language, slow=slow)
        
        # Save to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_file:
            tmp_file_path = tmp_file.name
            tts.save(tmp_file_path)
        
        # Try to play audio using system default player
        try:
            # Try pygame first
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(tmp_file_path)
            pygame.mixer.music.play()
            
            # Wait for playback to finish
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            pygame.mixer.quit()
        except:
            # Fallback to system audio player
            try:
                if os.name == 'nt':  # Windows
                    os.startfile(tmp_file_path)
                    time.sleep(2)  # Wait for playback
                else:  # Linux/Mac
                    subprocess.run(['xdg-open', tmp_file_path], check=True)
                    time.sleep(2)
            except:
                # If all else fails, just save the file
                print(f"Audio saved to: {tmp_file_path}")
                return f"Audio saved to: {tmp_file_path}"
        
        # Clean up
        os.unlink(tmp_file_path)
        return "Success"
    except ImportError:
        return "Error: gtts not installed (pip install gtts)"
    except Exception as e:
        return f"Error: {e}"

def speak_with_edge_tts(text, voice_name="en-US-AriaNeural"):
    """Speak using Microsoft Edge TTS (neural voices)."""
    try:
        import edge_tts
        import asyncio
        import tempfile
        import subprocess
        import os
        
        async def _speak():
            try:
                # Create TTS
                communicate = edge_tts.Communicate(text, voice_name)
                
                # Save to temporary file
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_file:
                    tmp_file_path = tmp_file.name
                    await communicate.save(tmp_file_path)
                
                # Try to play audio using system default player
                try:
                    # Try pygame first
                    import pygame
                    pygame.mixer.init()
                    pygame.mixer.music.load(tmp_file_path)
                    pygame.mixer.music.play()
                    
                    # Wait for playback to finish
                    while pygame.mixer.music.get_busy():
                        await asyncio.sleep(0.1)
                    
                    pygame.mixer.quit()
                except:
                    # Fallback to system audio player
                    try:
                        if os.name == 'nt':  # Windows
                            os.startfile(tmp_file_path)
                            await asyncio.sleep(2)  # Wait for playback
                        else:  # Linux/Mac
                            subprocess.run(['xdg-open', tmp_file_path], check=True)
                            await asyncio.sleep(2)
                    except:
                        # If all else fails, just save the file
                        print(f"Audio saved to: {tmp_file_path}")
                        return f"Audio saved to: {tmp_file_path}"
                
                # Clean up
                os.unlink(tmp_file_path)
            except Exception as e:
                print(f"Edge TTS speaking error: {e}")
                raise e
        
        asyncio.run(_speak())
        return "Success"
    except ImportError:
        return "Error: edge-tts not installed (pip install edge-tts)"
    except Exception as e:
        return f"Error: {e}"

def speak_enhanced(text, provider="pyttsx3", **kwargs):
    """Enhanced speak function with multiple providers."""
    if provider == "pyttsx3":
        return speak_with_pyttsx3(
            text, 
            voice_id=kwargs.get('voice_id', 0),
            rate=kwargs.get('rate', 200),
            volume=kwargs.get('volume', 0.8)
        )
    elif provider == "gtts":
        return speak_with_gtts(
            text,
            language=kwargs.get('language', 'en'),
            slow=kwargs.get('slow', False)
        )
    elif provider == "edge":
        return speak_with_edge_tts(
            text,
            voice_name=kwargs.get('voice_name', 'en-US-AriaNeural')
        )
    else:
        return f"Unknown provider: {provider}"

def set_voice_provider(provider):
    """Set the voice provider."""
    global _voice_settings
    valid_providers = ["pyttsx3", "gtts", "edge"]
    
    if provider not in valid_providers:
        return f"Invalid provider. Available: {', '.join(valid_providers)}"
    
    _voice_settings["provider"] = provider
    return f"[OK] Voice provider set to: {provider}"

def get_voice_provider():
    """Get current voice provider."""
    return _voice_settings["provider"]

def install_voice_dependencies():
    """Install additional voice dependencies."""
    dependencies = {
        "gtts": "pip install gtts pygame",
        "edge-tts": "pip install edge-tts pygame",
        "azure": "pip install azure-cognitiveservices-speech"
    }
    
    print("[INFO] Voice Dependencies Installation Guide")
    print("="*50)
    
    for provider, command in dependencies.items():
        print(f"\n{provider.upper()}:")
        print(f"  Command: {command}")
        print(f"  Description: {get_provider_description(provider)}")
    
    print(f"\nTo install all: pip install gtts edge-tts pygame azure-cognitiveservices-speech")

def get_provider_description(provider):
    """Get description for voice provider."""
    descriptions = {
        "gtts": "Google Text-to-Speech - Online, multiple languages",
        "edge-tts": "Microsoft Edge TTS - High-quality neural voices",
        "azure": "Azure Cognitive Services - Professional voices"
    }
    return descriptions.get(provider, "Unknown provider")

def test_all_voices():
    """Test all available voice providers."""
    print("[INFO] Testing All Voice Providers")
    print("="*40)
    
    test_text = "Hello! This is a test of the voice system."
    
    # Test pyttsx3
    print("\n1. Testing pyttsx3 (System voices)...")
    result = speak_enhanced(test_text, "pyttsx3")
    print(f"   Result: {result}")
    
    # Test gTTS
    print("\n2. Testing gTTS (Google voices)...")
    result = speak_enhanced(test_text, "gtts", language="en")
    print(f"   Result: {result}")
    
    # Test Edge TTS
    print("\n3. Testing Edge TTS (Microsoft neural voices)...")
    result = speak_enhanced(test_text, "edge", voice_name="en-US-AriaNeural")
    print(f"   Result: {result}")

if __name__ == "__main__":
    print("🎤 Enhanced Voice System")
    print("="*30)
    
    # List all voices
    voices = list_available_voices_enhanced()
    for provider, voice_list in voices.items():
        print(f"\n{provider.upper()}:")
        if isinstance(voice_list, list):
            for voice in voice_list[:5]:  # Show first 5
                print(f"  - {voice}")
        else:
            print(f"  {voice_list}")
    
    # Show installation guide
    install_voice_dependencies()
