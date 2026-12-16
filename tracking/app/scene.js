(() => {
"use strict";
const RAD = Math.PI / 180;
const I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const upright = [0,1,0,0, -1,0,0,0, 0,0,1,0, 0,0,0,1];
const dot = (a, b) => a.reduce((sum, value, i) => sum + value * b[i], 0);
const cross = ([x, y, z], [u, v, w]) => [y*w - z*v, z*u - x*w, x*v - y*u];
const minus = (a, b) => a.map((value, i) => value - b[i]);
const unit = v => {
  const length = Math.hypot(...v);
  return length > 1e-9 ? v.map(x => x / length) : v.map(() => 0);
};
const mul = (a, b) => I.map((_, i) => {
  const r = i % 4, c = i - r;
  return a[r]*b[c] + a[r+4]*b[c+1] + a[r+8]*b[c+2] + a[r+12]*b[c+3];
});
const translate = (x, y, z) => [...I.slice(0, 12), x, y, z, 1];
const turnX = a => [1,0,0,0, 0,Math.cos(a),Math.sin(a),0, 0,-Math.sin(a),Math.cos(a),0, 0,0,0,1];
const turnZ = a => [Math.cos(a),Math.sin(a),0,0, -Math.sin(a),Math.cos(a),0,0, 0,0,1,0, 0,0,0,1];
const turnY = a => [Math.cos(a),0,-Math.sin(a),0, 0,1,0,0, Math.sin(a),0,Math.cos(a),0, 0,0,0,1];

function rotation([x,y,z,w]) {
  return [
    1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y),0,
    2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x),0,
    2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y),0,
    0,0,0,1,
  ];
}

function view(eye) {
  const z = unit(eye), x = unit(cross([0,1,0], z)), y = cross(z, x);
  return [x[0],y[0],z[0],0, x[1],y[1],z[1],0, x[2],y[2],z[2],0,
    -dot(x,eye),-dot(y,eye),-dot(z,eye),1];
}

function perspective(aspect) {
  const f = 1 / Math.tan(17 * RAD), near = .1, far = 90;
  return [f/aspect,0,0,0, 0,f,0,0, 0,0,(far+near)/(near-far),-1, 0,0,2*far*near/(near-far),0];
}

class Mesh {
  constructor() { this.vertices = []; }
  triangle(a,b,c, normals) {
    const normal = unit(cross(minus(b,a), minus(c,a)));
    [a,b,c].forEach((p,i) => this.vertices.push(...p,...(normals?.[i] ?? normal)));
  }
  quad(a,b,c,d) { this.triangle(a,b,c); this.triangle(a,c,d); }

  featureLines() {
    const edges = new Map();
    const keyFor = point => point.map(value => Math.round(value * 1e6)).join(",");
    for (let offset = 0; offset < this.vertices.length; offset += 18) {
      const points = [0,6,12].map(i => this.vertices.slice(offset+i,offset+i+3));
      const normals = [3,9,15].map(i => this.vertices.slice(offset+i,offset+i+3));
      for (let i = 0; i < 3; i++) {
        const j = (i+1)%3;
        const a = keyFor(points[i]), b = keyFor(points[j]);
        if (a === b) continue;
        const key = a < b ? a + "/" + b : b + "/" + a;
        const [first,last] = a < b ? [i,j] : [j,i];
        const existing = edges.get(key);
        if (existing) {
          existing.visible ||= dot(existing.first,normals[first]) < .95 ||
            dot(existing.last,normals[last]) < .95;
          existing.shared = true;
        } else {
          edges.set(key,{vertices:[...points[first],...points[last]],first:normals[first],
            last:normals[last],shared:false,visible:false});
        }
      }
    }
    return new Float32Array([...edges.values()].filter(edge => !edge.shared || edge.visible).flatMap(edge => edge.vertices));
  }
}

function lathe(profile, sides = 64) {
  const mesh = new Mesh();
  for (let row = 1; row < profile.length; row++) {
    const [x0,r0] = profile[row-1], [x1,r1] = profile[row];
    const point = (x,r,t) => [x,r*Math.cos(t),r*Math.sin(t)];
    const normal = t => unit([r0-r1,(x1-x0)*Math.cos(t),(x1-x0)*Math.sin(t)]);
    for (let j = 0; j < sides; j++) {
      const p = j*2*Math.PI/sides, q = (j+1)*2*Math.PI/sides;
      const a = point(x0,r0,p), b = point(x0,r0,q), c = point(x1,r1,q), d = point(x1,r1,p);
      mesh.triangle(a,b,c,[normal(p),normal(q),normal(q)]);
      mesh.triangle(a,c,d,[normal(p),normal(q),normal(p)]);
    }
  }
  return mesh;
}

function prism(outline, halfDepth, bevel) {
  const mesh = new Mesh();
  const center = outline.reduce(([x,y],[u,v]) => [x + u/outline.length,y + v/outline.length],[0,0]);
  const rings = [-halfDepth,-halfDepth+bevel,halfDepth-bevel,halfDepth].map((z,index) =>
    outline.map(([x,y]) => {
      const inset = index === 0 || index === 3 ? bevel*1.8 : 0;
      const [dx,dy] = unit([center[0]-x,center[1]-y]);
      return [x+dx*inset,y+dy*inset,z];
    }));
  for (let i = 1; i < outline.length - 1; i++) {
    mesh.triangle(rings[0][0],rings[0][i],rings[0][i+1]);
    mesh.triangle(rings[3][0],rings[3][i+1],rings[3][i]);
  }
  for (let r = 0; r < 3; r++) {
    for (let i = 0; i < outline.length; i++) {
      const j = (i+1) % outline.length;
      mesh.quad(rings[r][j],rings[r][i],rings[r+1][i],rings[r+1][j]);
    }
  }
  return mesh;
}

const shaderSource = {
  vertex: `
    attribute vec3 position;
    attribute vec3 normal;
    uniform mat4 clip;
    uniform mat4 model;
    varying vec3 n;
    varying vec3 worldPos;
    void main() {
      gl_Position = clip * vec4(position, 1.0);
      n = (model * vec4(normal, 0.0)).xyz;
      worldPos = (model * vec4(position, 1.0)).xyz;
    }`,
  fragment: `
    precision mediump float;
    uniform vec3 color;
    uniform vec3 eye;
    uniform float mode;
    varying vec3 n;
    varying vec3 worldPos;
    void main() {
      if (mode == 1.0) { gl_FragColor = vec4(color, 1.0); return; }
      vec3 N = normalize(n);
      vec3 key = normalize(vec3(0.25, 0.85, 0.55));
      vec3 fill = normalize(vec3(-0.45, 0.3, -0.85));
      vec3 V = normalize(eye - worldPos);
      float diffuse = max(0.0, dot(N, key));
      float specular = pow(max(0.0, dot(N, normalize(key+V))), 18.0);
      vec3 lit = color * (0.62 + diffuse * 0.52 + max(0.0, dot(N, fill)) * 0.16)
        + vec3(0.055) * specular;
      gl_FragColor = vec4(lit, 1.0);
    }`,
};

const colors = {
  // Reference vehicle: matte black body and fins, light-grey fin can, metal hardware.
  shell: [.19,.19,.19], dark: [.76,.76,.76], collar:[.29,.29,.29],
  lip:[.42,.42,.42], screw:[.58,.58,.58], blade:[.23,.23,.23],
  selected:[.62,.62,.62], steel:[.55,.55,.55], gold:[.35,.35,.35],
  nose:[.22,.22,.22], recess:[.05,.05,.05],
};

function createScene(canvas, selected, onPick, onError) {
  const gl = canvas.getContext("webgl", {alpha:true, antialias:true, premultipliedAlpha:false});
  if (!gl) throw new Error("WebGL is unavailable.");
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER,shaderSource.vertex],[gl.FRAGMENT_SHADER,shaderSource.fragment]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader,source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    gl.attachShader(program,shader);
    gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const position = gl.getAttribLocation(program,"position");
  const normal = gl.getAttribLocation(program,"normal");
  gl.enableVertexAttribArray(position);
  gl.enableVertexAttribArray(normal);
  const u = Object.fromEntries(["clip","model","mode","color","eye"].map(key => [key,gl.getUniformLocation(program,key)]));
  gl.enable(gl.DEPTH_TEST);
  gl.polygonOffset(1,1);

  function upload(mesh, color, transform = I) {
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
    gl.bufferData(gl.ARRAY_BUFFER,Float32Array.from(mesh.vertices),gl.STATIC_DRAW);
    const lines = mesh.featureLines();
    const lineBuffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER,lineBuffer);
    gl.bufferData(gl.ARRAY_BUFFER,lines,gl.STATIC_DRAW);
    return {buffer,count:mesh.vertices.length/6,color,transform,lineBuffer,lineCount:lines.length/3};
  }

  const cadBody = [];
  const cadFins = [];
  for (const [assembly,part,encoded] of globalThis.FinLabCad ?? []) {
    const bytes = Uint8Array.from(atob(encoded),byte => byte.charCodeAt(0));
    const packed = new DataView(bytes.buffer);
    const mesh = new Mesh();
    mesh.vertices = Array.from({length:bytes.length/2},(_,i) =>
      packed.getInt16(i*2,true) / (i%6 < 3 ? 4096 : 32767));
    const isHousing = assembly === "canards:1";
    if (isHousing && part >= 3 && part <= 6) {
      cadFins[part-3] = upload(mesh,colors.blade);
    } else {
      cadBody.push(upload(mesh,isHousing ? colors.dark : colors.shell));
    }
  }
  const hasCad = cadFins.filter(Boolean).length === 4 && cadBody.length > 0;
  canvas.closest(".viewer").querySelector(".viewport-label").textContent =
    hasCad ? "STEP assembly" : "Assembly preview";

  const body = [];
  const sleeve = (start,end,r,color) => {
    const d = Math.min(.027,(end-start)/3);
    body.push(upload(lathe([[start,r-.025],[start+d,r],[end-d,r],[end,r-.025]]),color));
  };
  sleeve(-3.45,-1.53,.8,colors.shell);
  sleeve(-3.50,-3.37,.82,colors.collar);
  sleeve(-3.43,-3.40,.827,colors.lip);
  body.push(upload(lathe([[-3.50,.80],[-3.50,.72],[-3.40,.69],[-3.28,.0]]),colors.recess));
  sleeve(-1.54,.81,.855,colors.dark);
  sleeve(-1.60,-1.44,.875,colors.collar);
  sleeve(.68,.87,.876,colors.collar);
  sleeve(.82,2.89,.80,colors.shell);
  sleeve(2.79,3.00,.831,colors.dark);
  sleeve(2.87,2.92,.845,colors.lip);
  sleeve(2.96,3.02,.825,colors.collar);
  body.push(upload(lathe([[3.01,.795],[3.18,.779],[3.38,.718],[3.56,.608],[3.72,.463],[3.83,.307],[3.88,.164],[3.90,0]]),colors.nose));
  sleeve(-2.72,-2.68,.802,colors.collar);
  sleeve(1.05,1.10,.803,colors.collar);
  const fastener = lathe([[0,0],[0,.045],[.018,.042],[.021,0]], 10);
  const bolt = upload(fastener,colors.screw);
  const ontoRadial = [0,1,0,0, -1,0,0,0, 0,0,1,0, 0,0,0,1];
  for (const [x,r] of [[-3.40,.81],[-1.5,.866],[.77,.87],[2.86,.832]]) {
    for (let i = 0; i < 8; i++) {
      const frame = mul(turnX((i+.5)*Math.PI/4),translate(x,r,0));
      body.push({...bolt,transform:mul(frame,ontoRadial)});
    }
  }

  const base = upload(prism([[-1.45,.77],[-1.33,1.02],[.40,1.02],[.68,.78]],.227,.044),colors.collar);
  const insert = upload(prism([[-1.37,.92],[-1.20,1.08],[.28,1.08],[.47,.92]],.17,.032),colors.steel);
  const shaft = upload(lathe([[-1.37,0],[-1.37,.106],[-1.32,.134],[-1.19,.134],[.24,.134],[.34,.106],[.34,0]],36),colors.lip);
  const stops = [-1.27,.17].map(x => upload(lathe([[x-.045,.131],[x-.037,.148],[x+.037,.148],[x+.045,.131]],28),colors.gold));
  const blade = upload(prism([[-1.34,.044],[-1.37,.97],[-1.31,1.03],[-.93,1.02],[.57,.11],[.56,.044]],.076,.026),colors.blade);
  const rib = upload(prism([[-1.29,.1],[-1.28,.91],[-1.19,.96],[-1.17,.1]],.079,.016),colors.steel);
  const root = upload(prism([[-1.24,0],[-1.13,.19],[.30,.15],[.40,0]],.122,.025),colors.steel);

  let azimuth = .30, elevation = .14;
  let zoom = 1, angles = [0,0,0,0], orientation = upright, pointer = null;
  let showEdges = true;
  const maxElevation = Math.PI/2 - .003;
  const cap = (value, min, max) => Math.min(max,Math.max(min,value));

  function draw(picking = false) {
    if (gl.isContextLost()) return;
    const scale = Math.min(window.devicePixelRatio || 1,2);
    const width = Math.max(1,Math.round(canvas.clientWidth*scale));
    const height = Math.max(1,Math.round(canvas.clientHeight*scale));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    gl.viewport(0,0,width,height);
    gl.clearColor(0,0,0,0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const aspect = width/height;
    const distance = Math.max(15.0,13.0/aspect)*zoom;
    const eye = [Math.sin(azimuth)*Math.cos(elevation),Math.sin(elevation),Math.cos(azimuth)*Math.cos(elevation)].map(x => x*distance);
    const vp = mul(perspective(aspect),view(eye));
    gl.uniform3fv(u.eye,eye);
    const edges = [];
    if (!picking && showEdges) gl.enable(gl.POLYGON_OFFSET_FILL);
    const drawPart = (part, frame, color) => {
      const model = mul(frame,part.transform);
      const clip = mul(vp,model);
      gl.uniformMatrix4fv(u.model,false,model);
      gl.uniformMatrix4fv(u.clip,false,clip);
      gl.uniform1f(u.mode,picking ? 1 : 0);
      gl.uniform3fv(u.color,color);
      gl.bindBuffer(gl.ARRAY_BUFFER,part.buffer);
      gl.vertexAttribPointer(position,3,gl.FLOAT,false,24,0);
      gl.vertexAttribPointer(normal,3,gl.FLOAT,false,24,12);
      gl.drawArrays(gl.TRIANGLES,0,part.count);
      if (!picking && showEdges && part.lineCount) edges.push({part,clip});
    };
    const black = [0,0,0];
    const drawBody = hasCad ? cadBody : body;
    drawBody.forEach(part => drawPart(part,orientation,picking ? black : part.color));
    for (let i = 0; i < 4; i++) {
      const frame = mul(orientation,turnX(i*Math.PI/2));
      const code = [(i+1)*48/255,0,0];
      if (hasCad) {
        // Keep the dashboard's radial fin animation in the imported display frame.
        const pivot = translate(-1.17,0,0);
        const swing = mul(mul(pivot,turnY(angles[i]*RAD)),translate(1.17,0,0));
        const frameFromPart = mul(mul(frame,swing),turnX(-i*Math.PI/2));
        const part = cadFins[i];
        drawPart(part,frameFromPart,picking ? code : i === selected ? colors.selected : part.color);
        continue;
      }
      const hinge = mul(frame,translate(0,1.015,0));
      // The spindle points outward from the body through the fin root.
      // Rotate about its modeled chordwise location in the blade's local frame.
      const spindleX = -.42;
      const spindle = mul(hinge,translate(spindleX,0,0));
      const swing = mul(mul(spindle,turnY(angles[i]*RAD)),translate(-spindleX,0,0));
      const drawOn = (part,parent,isBlade = false) => drawPart(part,parent,
        picking ? code : isBlade && i === selected ? colors.selected : part.color);
      drawOn(base,frame);
      drawOn(insert,frame);
      drawOn(shaft,hinge);
      stops.forEach(part => drawOn(part,hinge));
      drawOn(root,swing);
      drawOn(blade,swing,true);
      drawOn(rib,swing);
    }
    gl.disable(gl.POLYGON_OFFSET_FILL);
    if (edges.length) {
      gl.uniform1f(u.mode,1);
      gl.uniform3fv(u.color,[.075,.075,.075]);
      gl.disableVertexAttribArray(normal);
      for (const {part,clip} of edges) {
        gl.uniformMatrix4fv(u.clip,false,clip);
        gl.bindBuffer(gl.ARRAY_BUFFER,part.lineBuffer);
        gl.vertexAttribPointer(position,3,gl.FLOAT,false,12,0);
        gl.drawArrays(gl.LINES,0,part.lineCount);
      }
      gl.enableVertexAttribArray(normal);
    }
  }

  function pick(clientX,clientY) {
    const box = canvas.getBoundingClientRect();
    if (clientX < box.left || clientX >= box.right || clientY < box.top || clientY >= box.bottom) return;
    const pixel = new Uint8Array(4);
    draw(true);
    gl.readPixels(Math.floor((clientX-box.left)*canvas.width/box.width),
      canvas.height-1-Math.floor((clientY-box.top)*canvas.height/box.height),
      1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
    draw();
    if (pixel[0] && pixel[0] % 48 === 0 && pixel[0] <= 192) onPick(pixel[0]/48-1);
  }

  function changeZoom(factor) { zoom = cap(zoom*factor,.60,2.5); draw(); }
  function orbit(dx,dy) {
    azimuth -= dx*.008;
    elevation = cap(elevation+dy*.008,-maxElevation,maxElevation);
    draw();
  }
  canvas.addEventListener("pointerdown",event => {
    if (event.button !== 0 || pointer) return;
    pointer = {id:event.pointerId,x:event.clientX,y:event.clientY,travel:0};
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove",event => {
    if (pointer?.id !== event.pointerId) return;
    const dx = event.clientX-pointer.x, dy = event.clientY-pointer.y;
    pointer.x = event.clientX;
    pointer.y = event.clientY;
    pointer.travel += Math.hypot(dx,dy);
    if (pointer.travel > 4) orbit(dx,dy);
  });
  canvas.addEventListener("pointerup",event => {
    if (pointer?.id !== event.pointerId) return;
    const {travel} = pointer;
    pointer = null;
    if (travel <= 4) pick(event.clientX,event.clientY);
  });
  canvas.addEventListener("lostpointercapture",() => { pointer = null; });
  canvas.addEventListener("wheel",event => {
    event.preventDefault();
    const dy = event.deltaY*(event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? canvas.clientHeight : 1);
    changeZoom(Math.exp(cap(dy,-500,500)*.001));
  },{passive:false});
  canvas.addEventListener("keydown",event => {
    const directions = {ArrowLeft:[18,0],ArrowRight:[-18,0],ArrowUp:[0,18],ArrowDown:[0,-18]};
    if (directions[event.key]) orbit(...directions[event.key]);
    else if (["+","=","-"].includes(event.key)) changeZoom(event.key === "-" ? 1.14 : .88);
    else return;
    event.preventDefault();
  });
  canvas.addEventListener("webglcontextlost",event => {
    event.preventDefault();
    onError("The graphics context was lost. Reload the page to restart the 3D viewer.");
  });
  new ResizeObserver(() => draw()).observe(canvas);
  return {
    update(fin,values,pose) { selected = fin; angles = values; orientation = mul(upright,rotation(pose)); draw(); },
    zoom: changeZoom,
    setEdges(visible) { showEdges = visible; draw(); },
    setView(direction) {
      const views = {front:[0,0], side:[Math.PI/2,0], reset:[.30,.14]};
      [azimuth,elevation] = views[direction];
      zoom = 1;
      draw();
    },
  };
}

globalThis.FinLabScene = {createScene,cross,dot,rotation,unit};
})();
