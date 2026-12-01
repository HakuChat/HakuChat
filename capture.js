class HaruCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.chunk = new Int16Array(2048);
    this.count = 0;
  }
  process(inputs) {
    const samples = inputs[0]?.[0];
    if (!samples) return true;
    for (const sample of samples) {
      this.chunk[this.count++] = Math.round(Math.min(1, Math.max(-1, sample)) * 32767);
      if (this.count === this.chunk.length) {
        this.port.postMessage(this.chunk.buffer, [this.chunk.buffer]);
        this.chunk = new Int16Array(2048);
        this.count = 0;
      }
    }
    return true;
  }
}
registerProcessor("haru-capture", HaruCapture);
