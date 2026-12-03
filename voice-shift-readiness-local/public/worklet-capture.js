/**
 * Fixed-size mic framing in the audio thread.
 * Posts 512-sample blocks (32 ms at 16 kHz) as transferable Float32Arrays.
 */
class ShiftCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(512);
    this.fill = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0]) return true;
    const channel = input[0];

    for (let i = 0; i < channel.length; i++) {
      this.block[this.fill++] = channel[i];
      if (this.fill === this.block.length) {
        const out = this.block.slice();
        this.port.postMessage(out, [out.buffer]);
        this.fill = 0;
      }
    }
    return true;
  }
}

registerProcessor("shift-capture", ShiftCapture);
