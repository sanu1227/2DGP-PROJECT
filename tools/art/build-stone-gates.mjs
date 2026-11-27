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
      <linearGradient id="veil" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#87eee3" stop-opacity=".18"/><stop offset=".2" stop-color="#66dadb" stop-opacity=".72"/><stop offset=".72" stop-color="#478dbe" stop-opacity=".55"/><stop offset="1" stop-color="#b1fff0" stop-opacity=".30"/></linearGradient>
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
    wire: '<path d="M4 16h24v19H4Zm0 52h24v19H4Zm0 52h24v19H4Zm160-104h24v19h-24Zm0 52h24v19h-24Zm0 52h24v19h-24Z" fill="url(#copper)" stroke="#332e2b" stroke-width="3"/>',
    light: '<path d="M4 22h14l8 14v87l-8 14H4Zm184 0h-14l-8 14v87l8 14h14Z" fill="#24464c" stroke="#28373c" stroke-width="4"/><path d="M15 33l6 8v77l-6 8Zm162 0-6 8v77l6 8Z" fill="url(#glass)" stroke="#93d4cc" stroke-width="2"/>',
    worker: '<path d="M4 38h22v22H4zm0 57h22v22H4zm162-57h22v22h-22zm0 57h22v22h-22z" fill="#694c3c" stroke="#342825" stroke-width="3"/><path d="M15 38v22m0 35v22M177 38v22m0 35v22" stroke="#a28162" stroke-width="5"/>',
  };
  return svg(tracks + mounts[kind]);
}

const pressure = svg([12, 36, 60, 87, 115, 143, 168].map(x => bar(x, 12)).join('') + `
  ${crossbar(29, 15)}${crossbar(98, 23)}
  <path d="M82 89h28l8 12v24l-8 7H82l-8-7v-24Z" fill="#6c6b66" stroke="#292b30" stroke-width="3"/>
  <path d="M85 103h22l3 11H82Z" fill="#33363b" stroke="#838883" stroke-width="2"/>
  <path d="M79 121h34m-26 8h19" stroke="#9f9c91" opacity=".48"/>`);

const wire = svg([4, 99].map(x => `<path d="M${x} 3h89v147h-89Z" fill="#242831" stroke="#211e23" stroke-width="3"/>
    ${[9, 35, 61, 87, 113, 139].map(y => `<rect x="${x + 3}" y="${y}" width="83" height="17" rx="2" fill="url(#crossbar)"/>
      <path d="M${x + 6} ${y + 2}h75" stroke="#a6b5b8" opacity=".70" stroke-width="2"/>`).join('')}`).join('') + `
  <path d="M85 13h8v128h-8Zm14 0h8v128h-8Z" fill="url(#copper)" stroke="#352d2a" stroke-width="2"/>`);

const light = svg(`<path d="M7 15Q96 -2 185 15v129q-89 17-178 0Z" fill="url(#veil)"/>
  <path d="M7 16Q96 0 185 16M7 144q89 16 178 0" fill="none" stroke="#9af0ec" stroke-width="4" opacity=".79"/>
  <path d="M7 10v142m178-142v142" stroke="#b2f6e7" stroke-width="4" opacity=".80"/>
  <path d="M10 55q49-21 84 0t88 0M10 82q46-16 84 0t88 0m-172 32q60-5 82 0t90 0" fill="none"
    stroke="#b6f6ed" stroke-width="4" opacity=".43"/>
  <path d="M10 68q55-15 87 0t85 0M10 111q49-14 89 0t83 0" fill="none" stroke="#e0fff9" stroke-width="2" opacity=".72"/>`);

const swingLeaf = `<path d="M4 37 32 9h30l29 29v102l-14 13H10l-6-10Z" fill="#4a3733" stroke="#29272b" stroke-width="4"/>
  <path d="M9 37 35 15h24l26 25v98l-10 9H12l-3-8Z" fill="url(#socket)"/>
  <path d="M18 38v101m19-121v123m23-120v120m19-103v100" stroke="#312927" stroke-width="4"/>
  <path d="M12 35 36 18h23l23 22M11 143h64l7-8" fill="none" stroke="#8e705f" stroke-width="3"/>
  <path d="M8 48h52l13 8-12 7H8Zm0 54h52l13 8-12 7H8Z" fill="url(#bone)" stroke="#43352f" stroke-width="3"/>
  ${rivets([15, 57], 56)}${rivets([15, 57], 110)}
  <path d="M70 84q0-10 9-10t8 10q0 11-8 11t-9-11Z" fill="none" stroke="#b29273" stroke-width="4"/>`;
const worker = svg(`${swingLeaf}<g transform="translate(192 0) scale(-1 1)">${swingLeaf}</g>`);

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
