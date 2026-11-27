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
      <linearGradient id="socket" x2=".35" y2="1"><stop stop-color="#7a786d"/><stop offset=".19" stop-color="#535452"/><stop offset="1" stop-color="#2b3032"/></linearGradient>
      <linearGradient id="copper" x2=".23" y2="1"><stop stop-color="#d7a778"/><stop offset=".25" stop-color="#ab714d"/><stop offset=".58" stop-color="#8c5740"/><stop offset="1" stop-color="#5a453a"/></linearGradient>
      <linearGradient id="glass" x2=".55" y2="1"><stop stop-color="#b6dbca"/><stop offset=".28" stop-color="#70aeab"/><stop offset=".67" stop-color="#387271"/><stop offset="1" stop-color="#26434b"/></linearGradient>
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
const crownPipes = 'M29 42h69l21 22h40m-130 11h64l21 22h45M29 106h57l20 20h53';
const crowns = {
  pressure: svg(`<path d="M10 30h31l9 16h92l9-16h31v100h-31l-9-16H50l-9 16H10Z"
      fill="#2d2d30" stroke="#25272b" stroke-width="6" opacity=".84"/>
    <path d="M16 33h22l9 21h98l9-21h22v89h-22l-10-19H48l-10 19H16Z" fill="url(#socket)"/>
    <path d="M16 34h21l10 20h98l10-20h21M50 103h92" fill="none" stroke="#a2a29b" stroke-width="2.5"/>
    <path d="M31 72h38l7-9h40l7 9h38v15h-38l-7 8H76l-7-8H31Z" fill="url(#crossbar)" stroke="#23292c" stroke-width="3"/>
    <path d="M35 73h35l8-8h36M84 80h23m-19 6h18M150 56l9-6m-5 46 9-4" fill="none" stroke="#aaa397" stroke-width="1.5"/>
    ${rivets([25, 167], 46)}${rivets([25, 167], 109)}`),
  wire: svg(`<path d="M17 24h91l20 24h44v91h-61l-20-16H17Z" fill="url(#socket)" stroke="#302b29" stroke-width="5"/>
    <path d="M19 25h88l20 24h44M19 118h72" fill="none" stroke="#999388" stroke-width="2.5"/>
    <path d="${crownPipes}" fill="none" stroke="#332826" stroke-width="13" stroke-linejoin="round"/>
    <path d="${crownPipes}" fill="none" stroke="url(#copper)" stroke-width="8" stroke-linejoin="round"/>
    <path d="M31 40h33m12 0h21l19 21h39M31 73h57m32 22h35M31 104h54l18 18h29" fill="none" stroke="#d2a581" stroke-width="2"/>
    <path d="M53 45h10m50 50h10m-57 12h12m52-42h12" fill="none" stroke="#659080" stroke-width="2.7" opacity=".85"/>
    <path d="M19 33h13v79H19Zm137 24h12v76h-12Z" fill="url(#crossbar)" stroke="#393232" stroke-width="3"/>
    ${rivets([25], 50)}${rivets([162], 105)}`),
  light: svg(`<path d="M10 120 96 19l86 101-20 14-66-75-66 75Z" fill="#31464a" stroke="#263438" stroke-width="5"/>
    <path d="m20 121 76-90 76 90-10 6-66-77-66 77Z" fill="url(#glass)"/>
    <path d="M26 117 96 35l70 82" fill="none" stroke="#a2cfc1" stroke-width="3"/>
    <path d="m39 98 10 7m17-37 10 6m40 0 10-6m17 37 10-7" stroke="#3f6667" stroke-width="4"/>
    <path d="m96 22 24 47-24 59-24-59Z" fill="#56665d" stroke="#304b4c" stroke-width="5"/>
    <path d="m96 31 18 40-18 47-18-47Z" fill="url(#glass)"/>
    <path d="m96 31 0 56-18-16Zm0 56 18-16-18 47Z" fill="#c7e2d1" opacity=".79"/>
    <path d="M96 38 83 68m19 25-5 16" stroke="#daebda" stroke-width="2"/>`),
  worker: svg(`<path d="M10 30l18-14 28 39-9 55-25 26-10-13L29 86Zm172 0-18-14-28 39 9 55 25 26 10-13-17-37Z"
      fill="url(#bone)" stroke="#55433d" stroke-width="5"/>
    <path d="m28 26 17 28-6 45m125-73-17 28 6 45M33 50l8 7-6 17m121-24-8 7 6 17" fill="none" stroke="#dfc7a7" stroke-width="3" opacity=".72"/>
    <path d="m70 51 13-15 13-5 13 4 13 15 6 27-7 19-10 10-3 21-12 8-12-8-3-21-10-10-7-19Z"
      fill="url(#bone)" stroke="#4e3c36" stroke-width="5"/>
    <path d="m72 62 9-15 17-10 14 9 5 13-21 5Z" fill="#d2bb9e" opacity=".61"/>
    <path d="M72 73q9-9 19 0l-5 17-12-4Zm48 0q-9-9-19 0l5 17 12-4ZM97 85l7 15-8 5-7-6Z" fill="#493833"/>
    <path d="m73 72 11-4 7 4m29 0-11-4-7 4m-17 38 11 4 12-4m-18 5v10m6-9v13m6-14v10" fill="none" stroke="#a89178" stroke-width="2"/>
    <path d="m104 39 1 10-6 7m-17 46 4 6m26-12-4 6" fill="none" stroke="#766354" stroke-width="1.5"/>`),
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
