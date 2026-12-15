// Read German aloud with the browser's built-in speech synthesis. Free and
// on-device. (Speech recognition was removed: it is unreliable on iPhone.)

const LANG = "de-DE";

export function speak(text: string, rate = 0.9) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = LANG;
  u.rate = rate;
  const voice = speechSynthesis.getVoices().find((v) => v.lang.startsWith("de"));
  if (voice) u.voice = voice;
  speechSynthesis.speak(u);
}

export const canSpeak = "speechSynthesis" in window;
