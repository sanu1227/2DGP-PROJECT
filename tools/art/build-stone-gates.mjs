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

const wireTrace = 'M22 40h44v32h17v34H52v20H22m148-86h-44v32h-17v34h31v20h30';
const wire = svg([8, 100].map(x => `<path d="M${x} 5h84v130l-10 12H${x + 8}l-8-9Z"
      fill="url(#crossbar)" stroke="#292833" stroke-width="4"/>
    <path d="M${x + 6} 19h72v111H${x + 6}Z" fill="#33363a" stroke="#75716c" stroke-width="3"/>
    ${rivets([x + 12, x + 72], 14)}${rivets([x + 12, x + 72], 136)}`).join('') + `
  <path d="${wireTrace}" fill="none" stroke="#28222a" stroke-width="11" stroke-linejoin="round"/>
  <path d="${wireTrace}" fill="none" stroke="#ba8e63" stroke-width="6.5" stroke-linejoin="round"/>
  <path d="M22 38h44m60 0h44M52 124H22m118 0h30" stroke="#d0a980" opacity=".64"/>
  ${[22, 170, 22, 170].map((x, i) => `<circle cx="${x}" cy="${i < 2 ? 40 : 126}" r="5" fill="#3b3330" stroke="#ae8a66" stroke-width="2"/>`).join('')}
  <path d="M90 64h12l6 7v28l-6 7H90l-6-7V71Z" fill="#4a4b4d" stroke="#a17d60" stroke-width="2"/>
  <path d="M95 71v27" stroke="#b4946c" stroke-width="3"/>`);

const lattice = 'M14 76 53 21l43 56-43 56Zm82 1 43-56 39 55-39 57Z';
const light = svg([10, 173].map(x => bar(x, 9)).join('') + `
  <path d="M16 81 53 22 96 43l43-21 37 59-37 57-43-26-43 26Z" fill="#2d4e50" fill-opacity=".78" stroke="#31424b" stroke-width="4"/>
  <path d="${lattice}" fill="none" stroke="#283439" stroke-width="10" stroke-linejoin="bevel"/>
  <path d="${lattice}" fill="none" stroke="#688681" stroke-width="3" stroke-linejoin="bevel"/>
  <path d="m96 30 29 47-29 47-29-47Z" fill="#2f5555" stroke="#25363a" stroke-width="5"/>
  <path d="m96 39 22 38-22 38-22-38Z" fill="#6cb8ad" stroke="#accfc2" stroke-width="3"/>
  <path d="M96 39v47l-22-9Zm0 47 22-9-22 38Z" fill="#b3ded0"/>
  <path d="M96 39v47l22-9Z" fill="#408278"/>
  <path d="m95 48-13 24" stroke="#e1ebe1" opacity=".70" stroke-width="2"/>`);

const worker = svg([17, 162].map(x => bar(x, 13)).join('') + `
  <path d="M20 18 44 31 70 21 96 32l26-11 26 10 24-13v112l-25 17-25-8-26 14-26-14-25 8-25-17Z"
    fill="#4c3941" stroke="#221e27" stroke-width="5"/>
  <path d="M22 31 44 45l26-12 26 15 26-15 26 12 22-14M22 117l23 17 25-8 26 13 26-13 25 8 23-17"
    fill="none" stroke="#786360" stroke-width="5"/>
  <path d="m25 43 9-6 52 38-8 11-55-35Zm142 0-9-6-52 38 8 11 55-35ZM24 118l9 7 53-37-8-11-56 33Zm144 0-9 7-53-37 8-11 56 33Z"
    fill="url(#bone)" stroke="#373038" stroke-width="3"/>
  <path d="m31 44 42 29m88-29-42 29m-88 42 42-28m88 28-42-28" fill="none" stroke="#d0bc9f" opacity=".40"/>
  <path d="M82 62 96 57l14 5 7 11v14l-7 6-3 12H85l-3-12-7-6V73Z" fill="url(#bone)" stroke="#372e33" stroke-width="3"/>
  <path d="m81 76 10-1v8l-8 2Zm30 0-10-1v8l8 2ZM96 86l4 7h-8Zm-8 11h16v7H88Z" fill="#40373b"/>
  <path d="M93 97v7m6-7v7" stroke="#aaa092"/>`);

const panels = { pressure, wire, light, worker };
const crowns = {
  pressure: svg(`<path d="M7 28h32v21h114V28h32v105h-32v-22H39v22H7Z"
      fill="#292d33" stroke="#172026" stroke-width="6"/>
    <path d="M7 34h27v22h124V34h27v85h-27V99H34v20H7Z" fill="url(#crossbar)"/>
    <path d="M38 70h116v22H38Z" fill="#3e4245" stroke="#969995" stroke-width="3"/>
    <path d="M19 42v74m153-74v74" stroke="#8d918e" stroke-width="4"/>
    ${rivets([20, 172], 53)}${rivets([20, 172], 107)}`),
  wire: svg(`<path d="M14 16h98l19 26h46v95h-64l-16-20H14Z" fill="#363538" stroke="#28272b" stroke-width="5"/>
    <path d="M24 36h78l19 24h48m-145 10h72l19 24h54m-145 9h64l17 20h64" fill="none"
      stroke="#29232a" stroke-width="14" stroke-linecap="round"/>
    <path d="M24 36h78l19 24h48m-145 10h72l19 24h54m-145 9h64l17 20h64" fill="none"
      stroke="#a77651" stroke-width="8" stroke-linecap="round"/>
    <path d="M24 34h78m-78 34h72m-72 33h64" stroke="#d4a277" stroke-width="3"/>
    <path d="M15 24h14v91H15Zm149 24h14v87h-14Z" fill="url(#crossbar)" stroke="#393232" stroke-width="3"/>`),
  light: svg(`<path d="M8 124 96 18l88 106-16 12-72-79-72 79Z" fill="#243e43" stroke="#364347" stroke-width="7"/>
    <path d="M18 123 96 33l78 90" fill="none" stroke="#568f8d" stroke-width="13"/>
    <path d="M23 119 96 36l73 83" fill="none" stroke="#8dc7bd" stroke-width="4"/>
    <path d="m96 29 21 39-21 48-21-48Z" fill="#31665f" stroke="#abcfc2" stroke-width="4"/>
    <path d="m96 37 0 45-17-13Z" fill="#a6d6c8"/>`),
  worker: svg(`<path d="M9 29 27 14l32 40-9 64-26 26-13-14 16-41ZM183 29l-18-15-32 40 9 64 26 26 13-14-16-41Z"
      fill="url(#bone)" stroke="#4b3938" stroke-width="6"/>
    <path d="M28 29 46 57l-9 47m127-75-18 28 9 47" fill="none" stroke="#e2cbb0" stroke-width="6" opacity=".66"/>
    <path d="M61 58 77 35l19-6 19 6 16 23v37l-12 13-8 27H81l-8-27-12-13Z"
      fill="url(#bone)" stroke="#483839" stroke-width="6"/>
    <path d="m73 66 17 4-4 19-13-4Zm46 0-17 4 4 19 13-4ZM96 86l7 17H89Zm-12 27h24v14H84Z" fill="#493633"/>
    <path d="M92 113v14m8-14v14" stroke="#ad9881" stroke-width="3"/>`),
};
const manifest = { atlases: { [atlas]: atlasFile }, sprites: {} };
const layers = [];
for (const [column, [kind, panel]] of Object.entries(panels).entries()) {
  const sprites = [['panel', panel], ['rails', trim(kind)], ['crown', crowns[kind]]];
  for (const [row, [part, input]] of sprites.entries()) {
    const left = column * width;
    const top = row * height;
    layers.push({ input, left, top });
    manifest.sprites[`stone_${kind}_${part}`] = [atlas, left, top, width, height];
  }
}

await sharp({ create: { width: width * Object.keys(panels).length, height: height * 3, channels: 4, background: '#00000000' } })
  .composite(layers).png().toFile(path.join(root, atlasFile));
await writeFile(path.join(root, 'stone_gates.json'), `${JSON.stringify(manifest, null, 2)}\n`);
