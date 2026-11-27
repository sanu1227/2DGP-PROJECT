import { writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import sharp from 'sharp';

const root = fileURLToPath(new URL('../../assets/topdown_v2/', import.meta.url));
const width = 192;
const height = 160;
const atlas = 'stone_gates';
const atlasFile = 'atlases/stone_gates.png';

function svg(body) {
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 192 160">
    <defs>
      <linearGradient id="iron"><stop stop-color="#242a33"/><stop offset=".32" stop-color="#89919a"/><stop offset=".5" stop-color="#5d6772"/><stop offset="1" stop-color="#252c34"/></linearGradient>
      <linearGradient id="crossbar" x2="0" y2="1"><stop stop-color="#828891"/><stop offset=".32" stop-color="#4d5661"/><stop offset="1" stop-color="#252a33"/></linearGradient>
      <linearGradient id="bone" x2=".75" y2="1"><stop stop-color="#c6b79b"/><stop offset=".43" stop-color="#98917e"/><stop offset="1" stop-color="#514c49"/></linearGradient>
    </defs>${body}</svg>`);
}

function bar(x, w) {
  return `<path d="M${x} 2h${w}v136l-${w * .5} 17 -${w * .5} -17Z" fill="url(#iron)" stroke="#171b21" stroke-width="2"/>
    <path d="M${x + w * .32} 20v108m0 -62v29" stroke="#adb4b8" opacity=".26" stroke-width="1.5"/>`;
}

function rivets(xs, y) {
  return xs.map(x => `<circle cx="${x}" cy="${y}" r="3.4" fill="#222730"/>
      <path d="M${x - 2} ${y - .8}h3" stroke="#afb4b6" opacity=".70"/>`).join('');
}

function crossbar(y, depth) {
  return `<path d="M7 ${y}h178l5 4v${depth - 8}l-5 4H7l-5 -4v-${depth - 8}Z"
      fill="url(#crossbar)" stroke="#191c22" stroke-width="2"/>
    <path d="M10 ${y + 2}h172" stroke="#a6a7a6" opacity=".46"/>
    ${rivets([16, 50, 142, 176], y + depth / 2)}`;
}

function trim(kind) {
  const tracks = [4, 172].map(x => `<path d="M${x + 3} 1h10l3 5v143l-3 7H${x + 3}l-3 -5V6Z"
      fill="url(#iron)" stroke="#24252a" stroke-width="2"/>
    <path d="M${x + 5} 14v130" stroke="#282c31" stroke-width="4"/>`).join('');
  const mounts = {
    pressure: '<path d="M3 75h17v15H3zm169 0h17v15h-17z" fill="#686564" stroke="#2b2b31" stroke-width="2"/>',
    wire: '<path d="M10 22v34l6 6v30l-6 6v38m171-114v34l-6 6v30l6 6v38" fill="none" stroke="#967354" stroke-width="4"/>',
    light: '<path d="m10 52 7 18-7 20-7-20Zm172 0 7 18-7 20-7-20Z" fill="#4e958e" stroke="#374f51" stroke-width="2"/>',
    worker: '<path d="m6 56 6-5 5 4v40l-6 6-5-4zm170 0 6-5 5 4v40l-6 6-5-4z" fill="url(#bone)" stroke="#3f3734" stroke-width="2"/>',
  };
  return svg(tracks + mounts[kind]);
}

const pressure = svg([12, 36, 60, 87, 115, 143, 168].map(x => bar(x, 12)).join('') + `
  ${crossbar(29, 15)}${crossbar(98, 23)}
  <path d="M82 89h28l8 12v24l-8 7H82l-8-7v-24Z" fill="#6c6b66" stroke="#292b30" stroke-width="3"/>
  <path d="M85 103h22l3 11H82Z" fill="#33363b" stroke="#838883" stroke-width="2"/>
  <path d="M79 121h34m-26 8h19" stroke="#9f9c91" opacity=".48"/>`);

const wireTrace = 'M16 44h45v26h25v32H52v20H23m153-78h-45v26h-25v32h34v20h29';
const wire = svg([12, 42, 70, 88, 110, 138, 168].map(x => bar(x, 11)).join('') + `
  ${crossbar(32, 18)}${crossbar(72, 14)}${crossbar(113, 16)}
  <path d="${wireTrace}" fill="none" stroke="#28222a" stroke-width="11" stroke-linejoin="round"/>
  <path d="${wireTrace}" fill="none" stroke="#ba8e63" stroke-width="6.5" stroke-linejoin="round"/>
  <path d="M16 42h44m72 0h43M54 120H23m114 0h31" stroke="#d0a980" opacity=".64"/>
  ${[16, 176, 23, 169].map((x, i) => `<circle cx="${x}" cy="${i < 2 ? 44 : 122}" r="4" fill="#3b3330" stroke="#ae8a66" stroke-width="2"/>`).join('')}
  <path d="M90 64h12l6 7v28l-6 7H90l-6-7V71Z" fill="#4a4b4d" stroke="#a17d60" stroke-width="2"/>
  <path d="M95 71v27" stroke="#b4946c" stroke-width="3"/>`);

const lattice = 'M14 76 53 21l43 56-43 56Zm82 1 43-56 39 55-39 57Z';
const light = svg([12, 48, 90, 134, 170].map(x => bar(x, 9)).join('') + `
  ${crossbar(29, 13)}${crossbar(113, 13)}
  <path d="${lattice}" fill="none" stroke="#283439" stroke-width="10" stroke-linejoin="bevel"/>
  <path d="${lattice}" fill="none" stroke="#688681" stroke-width="3" stroke-linejoin="bevel"/>
  <path d="m96 30 29 47-29 47-29-47Z" fill="#2f5555" stroke="#25363a" stroke-width="5"/>
  <path d="m96 39 22 38-22 38-22-38Z" fill="#6cb8ad" stroke="#accfc2" stroke-width="3"/>
  <path d="M96 39v47l-22-9Zm0 47 22-9-22 38Z" fill="#b3ded0"/>
  <path d="M96 39v47l22-9Z" fill="#408278"/>
  <path d="m95 48-13 24" stroke="#e1ebe1" opacity=".70" stroke-width="2"/>`);

const worker = svg([16, 55, 89, 126, 164].map(x => bar(x, 12)).join('') + `
  ${crossbar(29, 16)}${crossbar(113, 16)}
  <path d="m25 43 9-6 52 38-8 11-55-35Zm142 0-9-6-52 38 8 11 55-35ZM24 118l9 7 53-37-8-11-56 33Zm144 0-9 7-53-37 8-11 56 33Z"
    fill="url(#bone)" stroke="#373038" stroke-width="3"/>
  <path d="m31 44 42 29m88-29-42 29m-88 42 42-28m88 28-42-28" fill="none" stroke="#d0bc9f" opacity=".40"/>
  <path d="M82 62 96 57l14 5 7 11v14l-7 6-3 12H85l-3-12-7-6V73Z" fill="url(#bone)" stroke="#372e33" stroke-width="3"/>
  <path d="m81 76 10-1v8l-8 2Zm30 0-10-1v8l8 2ZM96 86l4 7h-8Zm-8 11h16v7H88Z" fill="#40373b"/>
  <path d="M93 97v7m6-7v7" stroke="#aaa092"/>`);

const panels = { pressure, wire, light, worker };
const manifest = { atlases: { [atlas]: atlasFile }, sprites: {} };
const layers = [];
for (const [column, [kind, panel]] of Object.entries(panels).entries()) {
  for (const [row, [part, input]] of [['panel', panel], ['rails', trim(kind)]].entries()) {
    const left = column * width;
    const top = row * height;
    layers.push({ input, left, top });
    manifest.sprites[`stone_${kind}_${part}`] = [atlas, left, top, width, height];
  }
}

await sharp({ create: { width: width * 4, height: height * 2, channels: 4, background: '#00000000' } })
  .composite(layers).png().toFile(path.join(root, atlasFile));
await writeFile(path.join(root, 'stone_gates.json'), `${JSON.stringify(manifest, null, 2)}\n`);
