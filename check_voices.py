import asyncio
import edge_tts

async def main():
    voices = await edge_tts.list_voices()
    indian_locales = ['hi-IN', 'kn-IN', 'ta-IN', 'te-IN', 'mr-IN', 'bn-IN', 'en-IN']
    for v in voices:
        if v['Locale'] in indian_locales:
            print(f"{v['Locale']} | {v['Gender']} | {v['ShortName']}")

if __name__ == '__main__':
    asyncio.run(main())
