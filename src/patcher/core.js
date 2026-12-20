// Voyager OS 3.6 -> 4.0 patcher core: SysEx codec, patch, zip. No DOM.
const VP = (() => {
  const HEADER = [0xF0, 0x04, 0x01, 0x00];
  const SIZE = 0x8000;
  const BANKS = 'ABCD';

  const CRC_T = (() => {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
      t[n] = c >>> 0;
    }
    return t;
  })();
  function crc32(u8) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < u8.length; i++) c = CRC_T[(c ^ u8[i]) & 0xFF] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }

  function keystream(n) {
    const out = new Uint8Array(n);
    let k = 0x71;
    for (let i = 0; i < n; i++) {
      out[i] = k;
      k = (k - 1) & 0xFF;
      k = ((k << 1) | (k >> 7)) & 0xFF;
    }
    return out;
  }

  function sum24(u8) {
    let s = 0;
    for (let i = 0; i < u8.length; i++) s = (s + u8[i]) & 0xFFFFFF;
    return s;
  }

  // -> {bank, image, stored, calc}; throws Error with a readable message
  function decode(syx) {
    const n = syx.length;
    if (n < 10 || HEADER.some((b, i) => syx[i] !== b) || syx[n - 1] !== 0xF7 || (syx[4] & 0x7C) !== 0x7C)
      throw new Error('not a Voyager firmware bank file');
    const bank = BANKS[syx[4] & 3];
    const raw = new Uint8Array(3 + SIZE);
    let acc = 0, nb = 0, o = 0;
    for (let i = 5; i < n - 1 && o < raw.length; i++) {
      acc |= (syx[i] & 0x7F) << nb;
      nb += 7;
      while (nb >= 8 && o < raw.length) { raw[o++] = acc & 0xFF; acc >>>= 8; nb -= 8; }
    }
    if (o < raw.length) throw new Error('file is too short');
    const ks = keystream(raw.length);
    for (let i = 0; i < raw.length; i++) raw[i] ^= ks[i];
    const stored = (raw[0] << 16) | (raw[1] << 8) | raw[2];
    const image = raw.slice(3);
    return { bank, image, stored, calc: sum24(image) };
  }

  function encode(image, bank) {
    const s = sum24(image);
    const plain = new Uint8Array(3 + SIZE);
    plain[0] = s >> 16; plain[1] = (s >> 8) & 0xFF; plain[2] = s & 0xFF;
    plain.set(image, 3);
    const ks = keystream(plain.length);
    for (let i = 0; i < plain.length; i++) plain[i] ^= ks[i];
    const out = [...HEADER, 0x7C | BANKS.indexOf(bank)];
    let acc = 0, nb = 0;
    for (let i = 0; i < plain.length; i++) {
      acc |= plain[i] << nb;
      nb += 8;
      while (nb >= 7) { out.push(acc & 0x7F); acc >>>= 7; nb -= 7; }
    }
    if (nb) out.push(acc & 0x7F);
    out.push(0xF7);
    return new Uint8Array(out);
  }

  function b64(s) {
    const bin = atob(s);
    const u = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
    return u;
  }

  // patch blob: u16 count, then per run u16 offset, u16 length, bytes (big-endian)
  function applyPatch(image, blob) {
    const out = image.slice();
    let p = 2;
    const count = (blob[0] << 8) | blob[1];
    for (let r = 0; r < count; r++) {
      const off = (blob[p] << 8) | blob[p + 1];
      const len = (blob[p + 2] << 8) | blob[p + 3];
      p += 4;
      out.set(blob.subarray(p, p + len), off);
      p += len;
    }
    return out;
  }

  // classify one dropped file against the data table
  function identify(bytes, data) {
    const d = decode(bytes);
    if (d.stored !== d.calc) throw new Error(`bank ${d.bank}: checksum does not match, the file is damaged`);
    const c = crc32(d.image);
    const info = data[d.bank];
    if (d.bank === 'B') return { bank: 'B', state: 'ignored' };
    if (c === info.orig_crc) return { bank: d.bank, state: 'original', image: d.image };
    if (c === info.new_crc) return { bank: d.bank, state: 'patched', image: d.image };
    return { bank: d.bank, state: 'unknown' };
  }

  function build(images, data) {
    const out = {};
    for (const b of 'ACD') {
      const img = applyPatch(images[b], b64(data[b].patch));
      if (crc32(img) !== data[b].new_crc) throw new Error(`bank ${b}: patched image failed its check`);
      out[b] = encode(img, b);
    }
    return out;
  }

  // minimal store-only zip
  function zip(files) {
    const enc = new TextEncoder();
    const parts = [], central = [];
    let off = 0;
    const d = new Date();
    const dosT = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    const dosD = ((d.getFullYear() - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate();
    for (const f of files) {
      const name = enc.encode(f.name), data = f.data, crc = crc32(data);
      const lh = new DataView(new ArrayBuffer(30));
      lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint16(6, 0, true);
      lh.setUint16(8, 0, true); lh.setUint16(10, dosT, true); lh.setUint16(12, dosD, true);
      lh.setUint32(14, crc, true); lh.setUint32(18, data.length, true); lh.setUint32(22, data.length, true);
      lh.setUint16(26, name.length, true); lh.setUint16(28, 0, true);
      parts.push(new Uint8Array(lh.buffer), name, data);
      const ch = new DataView(new ArrayBuffer(46));
      ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true);
      ch.setUint16(8, 0, true); ch.setUint16(10, 0, true); ch.setUint16(12, dosT, true); ch.setUint16(14, dosD, true);
      ch.setUint32(16, crc, true); ch.setUint32(20, data.length, true); ch.setUint32(24, data.length, true);
      ch.setUint16(28, name.length, true); ch.setUint32(42, off, true);
      central.push(new Uint8Array(ch.buffer), name);
      off += 30 + name.length + data.length;
    }
    const cdSize = central.reduce((s, x) => s + x.length, 0);
    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
    end.setUint32(12, cdSize, true); end.setUint32(16, off, true);
    const all = [...parts, ...central, new Uint8Array(end.buffer)];
    const out = new Uint8Array(all.reduce((s, x) => s + x.length, 0));
    let p = 0;
    for (const x of all) { out.set(x, p); p += x.length; }
    return out;
  }

  return { decode, encode, identify, build, zip, crc32 };
})();
if (typeof module !== 'undefined') module.exports = VP;
