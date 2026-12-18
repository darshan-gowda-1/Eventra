import * as T from "three";
import { sections, takenSeats } from "./concert";
import { position, block } from "./layout";

// Seated spectators occupy only unavailable seats. All body segments share a
// draw call and a phase per person, with more movement at the hands than hips.
export function installAudience(
  scene: T.Scene,
  clock: { value: number },
  compact = false,
) {
  const geo = new T.SphereGeometry(1, compact ? 6 : 9, compact ? 4 : 6);
  const mat = new T.MeshStandardMaterial({ roughness: 0.87 });
  const matrices: T.Matrix4[] = [],
    colors: T.Color[] = [],
    phases: number[] = [],
    amplitudes: number[] = [];
  const helper = new T.Object3D();
  for (const zone of sections) {
    const { angle } = block(zone);
    for (const id of takenSeats) {
      const base = position(zone, id);
      const phase = id * 57 + zone.x;
      const skin = [0x965434, 0xc38561, 0x664436, 0xc99b8b][id % 4];
      const shirt = [0x362440, 0x47385a, 0x8c4554, 0x28365c, 0x442638][id % 5];
      const height = 0.92 + 0.08 * Math.sin(phase);
      function part(
        color: number,
        x: number,
        y: number,
        z: number,
        w: number,
        h: number,
        d: number,
        pitch = 0,
        roll = 0,
        weight = 1,
      ) {
        helper.position
          .set(x, 0.42 + (y - 0.42) * height, z)
          .applyAxisAngle(T.Object3D.DEFAULT_UP, angle)
          .add(base);
        helper.rotation.set(pitch, angle, roll, "YXZ");
        helper.scale.set(w, h * height, d);
        helper.updateMatrix();
        matrices.push(helper.matrix.clone());
        colors.push(new T.Color(color));
        phases.push(phase);
        amplitudes.push(weight);
      }
      part(shirt, 0, 0.81, 0, 0.242, 0.39, 0.153, -0.085);
      part(skin, 0, 1.165, -0.03, 0.078, 0.11, 0.08);
      part(skin, 0, 1.334, -0.06, 0.126, 0.171, 0.14);
      part(0x211725, 0, 1.405, -0.02, 0.136, 0.13, 0.14);
      for (const side of [-1, 1]) {
        part(0x1e192e, 0.122 * side, 0.5, -0.18, 0.1, 0.27, 0.098, -1.53, 0, 0);
        part(
          0x1e192e,
          0.122 * side,
          0.285,
          -0.39,
          0.085,
          0.232,
          0.085,
          0,
          0,
          0,
        );
        const raised = (id + side) % 3 === 0;
        part(
          shirt,
          0.245 * side,
          raised ? 1.13 : 0.91,
          -0.057,
          0.075,
          0.17,
          0.08,
          raised ? -0.45 : 0.18,
          side * (raised ? -0.47 : 0.2),
        );
        part(
          skin,
          0.295 * side,
          raised ? 1.37 : 0.744,
          -0.204,
          0.054,
          0.175,
          0.056,
          raised ? -0.27 : 1.38,
          0,
          raised ? 1.7 : 1,
        );
        part(
          skin,
          0.292 * side,
          raised ? 1.545 : 0.71,
          -0.29,
          0.056,
          0.072,
          0.052,
          0,
          0,
          raised ? 2 : 1,
        );
        if (raised)
          part(
            0xff8d58,
            0.293 * side,
            1.49,
            -0.24,
            0.06,
            0.019,
            0.055,
            0,
            0,
            1.9,
          );
      }
    }
  }
  geo.setAttribute(
    "phase",
    new T.InstancedBufferAttribute(new Float32Array(phases), 1),
  );
  geo.setAttribute(
    "amplitude",
    new T.InstancedBufferAttribute(new Float32Array(amplitudes), 1),
  );
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.time = clock;
    shader.vertexShader =
      "uniform float time; attribute float phase; attribute float amplitude;\n" +
      shader.vertexShader.replace(
        "#include <project_vertex>",
        `
   vec4 mvPosition = instanceMatrix * vec4(transformed,1.);
   mvPosition.x+=sin(time*2.15+phase)*.026*amplitude;
   mvPosition.y+=sin(time*4.3+phase)*.017*amplitude;
   mvPosition=modelViewMatrix*mvPosition;
   gl_Position=projectionMatrix*mvPosition;
  `,
      );
  };
  const crowd = new T.InstancedMesh(geo, mat, matrices.length);
  matrices.forEach((m, i) => {
    crowd.setMatrixAt(i, m);
    crowd.setColorAt(i, colors[i]);
  });
  scene.add(crowd);
}

// Paper falls at terminal speed while it tumbles, catches a wash of light
// and fades at the floor. The clock freezes with the rest of the show.
export function confetti(scene: T.Scene, clock: { value: number }) {
  const bits = new T.InstancedBufferGeometry(),
    plane = new T.PlaneGeometry();
  bits.index = plane.index;
  bits.setAttribute("position", plane.attributes.position);
  bits.instanceCount = 850;
  bits.setAttribute(
    "drift",
    new T.InstancedBufferAttribute(
      Float32Array.from({ length: bits.instanceCount * 4 }, () =>
        Math.random(),
      ),
      4,
    ),
  );
  const pieces = new T.Mesh(
    bits,
    new T.ShaderMaterial({
      uniforms: { time: clock },
      side: T.DoubleSide,
      transparent: true,
      depthWrite: false,
      vertexShader: `
   uniform float time;
   attribute vec4 drift;
   varying vec4 foil;
   void main(){
     float age=fract(time*(.075+.045*drift.x)+drift.z);
     float angle=time*(2.+drift.z*4.)+drift.x*37.;
     vec3 p=vec3((drift.x-.5)*32.,19.*(1.-age),-10.+drift.y*19.);
     p.x+=sin(angle*.42)*.64+age*1.6;
     p.z+=cos(angle*.33)*.42;
     float x=position.x*.076, y=position.y*.157;
     p+=vec3(x*cos(angle)-y*sin(angle),x*sin(angle)+y*cos(angle),y*sin(angle*1.7));
     vec3 color=mix(vec3(1.,.3,.09),vec3(.54,.48,1.),step(.5,drift.w));
     float light=.48+.7*abs(cos(angle*1.7));
     foil=vec4(color*light,smoothstep(0.,.16,age)*(1.-smoothstep(.72,1.,age))*(.52+.33*sin(time*.48)));
     gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
   }`,
      fragmentShader: `varying vec4 foil;void main(){gl_FragColor=foil;}`,
    }),
  );
  pieces.frustumCulled = false;
  scene.add(pieces);
}
