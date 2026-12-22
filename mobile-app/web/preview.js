/* Anteprima locale durante il trascinamento. Ogni fotogramma parte dagli stessi
 * quattro raster del motore. Nessun risultato approssimato torna nello sviluppo.
 * Le grandezze ottiche e le maschere sono surrogate su scala di visualizzazione. */
(function () {
  'use strict';
  const layers = ['final', 'diffuse', 'stars', 'original'];
  const clamp = x => Math.max(0, Math.min(1, x));
  const luma = (r,g,b) => .213*r + .715*g + .072*b;
  const smooth = x => { x = clamp(x); return x*x*(3-2*x); };
  function surface(w,h) {
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    return canvas.getContext('2d', {willReadFrequently:true});
  }
  function fit(w,h,limit) {
    const scale = Math.min(1, limit / Math.max(w,h));
    return [Math.max(1, Math.round(w*scale)), Math.max(1, Math.round(h*scale))];
  }
  function raster(ctx,image) {
    const {width:w, height:h} = ctx.canvas;
    ctx.drawImage(image, 0,0,w,h);
    return ctx.getImageData(0,0,w,h).data;
  }

  // Stessa interpolazione cubica monotona delle curve del motore.
  function curve(points) {
    if (!points) return x => x;
    const x = [0,32,64,128,192,255], y = [0,...points,255];
    const m = [], d = [];
    for (let i=0;i<5;i++) d.push((y[i+1]-y[i])/(x[i+1]-x[i]));
    m.push(d[0]);
    for (let i=1;i<5;i++) m.push(2/(1/d[i-1]+1/d[i]));
    m.push(d[4]);
    return v => {
      v *= 255;
      const i = v<32 ? 0 : v<64 ? 1 : v<128 ? 2 : v<192 ? 3 : 4;
      const h = x[i+1]-x[i], t = (v-x[i])/h, u = 1-t;
      return (y[i]*u*u*(1+2*t)+y[i+1]*t*t*(1+2*u)+h*t*u*(u*m[i]-t*m[i+1]))/255;
    };
  }
  function tone(opts={}) {
    const {black=0,white=255,gamma=1,contrast=0} = opts || {};
    const rgb = curve(opts?.rgb);
    return ['red','green','blue'].map(k => {
      const color = curve(opts?.[k]);
      return v => {
        const x = clamp((255*v-black)/(white-black))**(1/gamma);
        return clamp(color(rgb(x+.028*contrast*(x*(1-x))**2*(2*x-1))));
      };
    });
  }
  // Una riga per ciascun livello. Inverti la vecchia curva prima di applicare
  // la nuova, evitando di applicare due volte i toni del render già sviluppato.
  function toneTable(old,now) {
    const table = new Uint8Array(256*4*3);
    const flags = ['finish','diffuse_finish','stars_finish'].map((key,j) => {
      if (JSON.stringify(old[key])===JSON.stringify(now[key])) return 0;
      const a=old[key] && tone(old[key]), b=tone(now[key]);
      let changed=0;
      for(let k=0;k<3;k++) {
        let x=0,previous=0,next=0;
        for(let i=0;i<256;i++) {
          let input=i/255;
          if (a && i!==0 && i!==255) {
            // Una sola scansione su ciascun canale monotono.
            while (next<input && x<1024) {
              previous=next;
              next=a[k](++x/1024);
            }
            input=(x-1+(input-previous)/Math.max(1e-8,next-previous))/1024;
          }
          const out=Math.round(255*b[k](input));
          table[1024*j+4*i+k]=out;
          if (i!==out) changed=1;
        }
      }
      return changed;
    });
    return {table,flags};
  }

  function params(o,sky) {
    const a=o.advanced || {};
    const p=(k,d=0)=>(a[k]??d)/100;
    const deconv = o.deconvolution ? o.deconv_detail??.65 : 0;
    const stellar = o.deconvolution ? o.deconv_stars??.50 : 0;
    const inv = p('psf_scale',100)/Math.sqrt(p('regularization',100));
    const strength=deconv*inv*(1-.44*p('ring_guard'));
    const noise=o.noise_amount??1;
    const nL=noise*(o.denoise_luma??o.denoise??.65);
    const nC=noise*(o.denoise_chroma??o.denoise??.65);
    const grad=(o.gradient??true) ? (o.mosaic_strength??1):0;
    const amount=p('spike_strength')||o.artificial_spikes||0;
    return {
      fine:[.53*(o.sharpen||0)+.33*strength*(1+p('fine_detail'))+.22*p('local_small'),
            .46*(o.contrast||0)+.30*strength*(1+p('medium_detail'))+.47*p('local_medium'),
            .26*(o.contrast||0)+.16*strength*(1+p('large_detail'))+.52*p('local_large'),
            strength*p('deconv_threshold')],
      noise:[nL*(.53+.24*p('noise_scale',100)-.36*p('preserve_texture')),
             nC*(.68+.21*p('noise_scale',100)),
             nL*.56*p('sky_denoise')+.44*noise*(o.sky_cleanup||0),
             nL*.35*p('preserve_faint')],
      sky:[a.sky_target ? a.sky_target/255 : sky, p('sky_softness')+.6*(o.sky_transition||0),
           p('faint_lift')+.52*(o.boost_signal||0),p('highlights')],
      field:[grad*(1.35-.35*p('grid_scale',100)-.45*p('gradient_protect')),
             +(o.neutralize??true),o.stretch||0,+(o.stellar_balance||false)],
      color:[p('color_gain',100)*(1+.60*(o.saturation||0)),p('vibrance'),
             p('temperature'),p('tint')],
      bias:[p('suppress_green'),o.halpha_color||0,o.galaxy_tint||0,o.sky_warmth||0],
      warm:[p('sat_red'),p('sat_yellow'),p('sat_green'),p('red_hue')*Math.PI/1.8],
      cool:[p('sat_cyan'),p('sat_blue'),p('sat_magenta'),p('cyan_hue')*Math.PI/1.8],
      size:[Math.log(p('star_size',100))-.88*(o.star_reduction||0)-
             .26*stellar*inv*(1-.68*p('ring_guard'))-.16*(o.shape_correction||0),
            p('star_light',100),p('halo_reduction'),p('protect_stars')],
      star:[p('star_color',100),p('star_temperature'),p('star_tint'),
            p('star_threshold',100)-.38*Number(!!o.dense_stars)],
      mix:[p('diffuse_opacity',100),p('stars_opacity',100),+(a.blend==='screen'),p('protect_lights')],
      spike:[amount,p('spike_length',100),p('spike_angle')*Math.PI/1.8,p('spike_threshold',80)]
    };
  }
  function relative(base,current) {
    const diff={};
    for (const k in current) diff[k]=current[k].map((x,i)=>x-base[k][i]);
    // Per intensità e saturazione lo zero deve spegnere il segnale anche
    // quando il render di partenza proviene da un cursore già modificato.
    for (const [k,i] of [['color',0],['star',0],['size',1]]) {
      if(base[k][i]>0) diff[k][i]=current[k][i]/base[k][i]-1;
    }
    // Apply the change to the remaining excess. A fully suppressed image
    // contains no such signal: keep the earlier reference when available.
    if(base.bias[0]<1) diff.bias[0]=Math.max(-4,diff.bias[0]/(1-base.bias[0]));
    return diff;
  }

  // Campionamento ridotto solo per livello del cielo e raggi ornamentali.
  function measure(images,w,h) {
    const ctx=surface(...fit(w,h,300)), width=ctx.canvas.width;
    const data=raster(ctx,images.diffuse);
    const hist=new Uint32Array(256);
    let count=0;
    for(let i=0;i<data.length;i+=4) {
      const value=Math.round(luma(data[i],data[i+1],data[i+2]));
      if (value) { hist[value]++; count++; }
    }
    let sky=0;
    for(let n=count*.29;n>0 && sky<255;) n-=hist[++sky];
    const stars=raster(ctx,images.stars);
    const samples=[];
    for(let i=0;i<stars.length;i+=4) {
      const peak=luma(stars[i],stars[i+1],stars[i+2]);
      if(peak>6) samples.push([(i/4%width+.5)/width, (Math.floor(i/4/width)+.5)/ctx.canvas.height, peak]);
    }
    samples.sort((a,b)=>b[2]-a[2]);
    const peaks=[];
    for (const [x,y,v] of samples) {
      if (v<samples[0][2]*.2 || peaks.length===12) break;
      if (peaks.every(q=>Math.hypot(x-q[0],y-q[1])>.032)) peaks.push([x,y,v/samples[0][2]]);
    }
    ctx.canvas.width=ctx.canvas.height=1;
    return {sky:Math.min(.4,sky/255),peaks};
  }
  function rays(ctx,peaks,before,after) {
    const {width:w,height:h}=ctx.canvas;
    ctx.fillStyle='black'; ctx.fillRect(0,0,w,h);
    ctx.globalCompositeOperation='lighter';
    [before,after].forEach(([power,length,angle,threshold],idx)=>{
      if (!power) return;
      const color=idx?'#00ff00':'#ff0000';
      for(const [x,y,v] of peaks) {
        if (v<threshold) continue;
        ctx.save(); ctx.translate(x*w,y*h); ctx.rotate(angle);
        const r=Math.max(9,Math.max(w,h)/30)*length*(.55+.45*v);
        const gradient=ctx.createLinearGradient(0,0,r,0);
        gradient.addColorStop(0,color); gradient.addColorStop(.24,color+'65');
        gradient.addColorStop(1,color+'00');
        ctx.fillStyle=gradient;
        for(let j=0;j<4;j++) {
          ctx.globalAlpha=.82*power*v; ctx.fillRect(0,-.55,r,1.1);
          ctx.globalAlpha=.12*power*v; ctx.fillRect(0,-1.7,r,3.4);
          ctx.rotate(Math.PI/2);
        }
        ctx.restore();
      }
    });
    ctx.globalCompositeOperation='source-over';
    return ctx.canvas;
  }

  const vs=`#version 300 es
    out vec2 uv;
    void main() {
      vec2 p=vec2(gl_VertexID==1?2.:0.,gl_VertexID==2?2.:0.);
      gl_Position=vec4(2.*p-1.,0.,1.); uv=vec2(p.x,1.-p.y);
    }`;
  const fs=`#version 300 es
    precision highp float;
    precision highp sampler2D;
    in vec2 uv;
    out vec4 pixel;
    uniform sampler2D whole,diffuse,stars,original,tones,rays;
    uniform vec4 fine,noise,sky,field,color,bias,warm,cool,size,star,oldMix,newMix;
    uniform vec3 lut;
    uniform vec2 texel;
    uniform vec2 recover;
    uniform float split,skyLevel;
    uniform int layer;
    uniform bool edited,hasRays,tonesOnly;
    const vec3 weights=vec3(.213,.715,.072);
    float Y(vec3 c) { return dot(weights,c); }
    vec3 transfer(vec3 c,int j) {
      if(lut[j]<.5) return c;
      vec3 x=(clamp(c,0.,1.)*255.+.5)/256.;
      float y=(float(j)+.5)/3.;
      return vec3(texture(tones,vec2(x.r,y)).r,texture(tones,vec2(x.g,y)).g,
                  texture(tones,vec2(x.b,y)).b);
    }
    vec3 adjust(vec3 c,float sat,float temp,float tint) {
      vec3 t=c*vec3(.23*temp+.09*tint,-.20*tint,-.23*temp+.09*tint);
      return c+sat*(c-Y(c))+t-Y(t);
    }
    vec3 selective(vec3 c) {
      if(!any(notEqual(warm,vec4(0)))&&!any(notEqual(cool,vec4(0)))) return c;
      float x=c.r-.5*(c.g+c.b),y=.8660254*(c.g-c.b);
      if(abs(x)+abs(y)<.00001) return c;
      float h=mod(atan(y,x)*.954929659,6.);
      float l[7]=float[7](warm.x,warm.y,warm.z,cool.x,cool.y,cool.z,warm.x);
      int i=min(5,int(h));
      float sat=mix(l[i],l[i+1],smoothstep(0.,1.,fract(h)));
      float a=warm.w*(1.-smoothstep(0.,1.,min(h,6.-h)))+cool.w*(1.-smoothstep(0.,1.,abs(h-3.)));
      float u=cos(a)*x-sin(a)*y,v=sin(a)*x+cos(a)*y;
      vec3 chroma=vec3(.6666667*u,-u/3.+.57735*v,-u/3.-.57735*v);
      return Y(c)+(1.+sat)*(chroma-Y(chroma));
    }
    float peak(vec2 offset) { return Y(texture(stars,uv+offset*texel).rgb); }
    vec3 blendLight(vec3 d,vec3 s,vec4 opt) {
      vec3 room=max(vec3(.00001),1.-d);
      vec3 a=s*(1.-opt.z*d);
      vec3 extra=max(vec3(0.),a-.65*room);
      return a-opt.w*extra*extra/(.35*room+extra);
    }
    void main() {
      if(layer==3||uv.x<split) { pixel=vec4(texture(original,uv).rgb,1.); return; }
      vec3 f=texture(whole,uv).rgb;
      vec3 b=texture(diffuse,uv).rgb;
      if(tonesOnly) {
        vec3 result=transfer(f,0);
        if(layer!=0) {
          vec3 diffuseTone=transfer(b,0);
          result=layer==1?diffuseTone:result-diffuseTone;
        }
        pixel=vec4(result,1.); return;
      }
      vec3 s=texture(stars,uv).rgb;
      if(!edited) { pixel=vec4(layer==0?f:layer==1?b:s,1.); return; }
      vec3 close=textureLod(diffuse,uv,1.35).rgb;
      vec3 mid=textureLod(diffuse,uv,3.).rgb;
      vec3 wide=textureLod(diffuse,uv,5.6).rgb;
      float y=Y(b),base=Y(close),m=Y(mid),w=Y(wide),signal=max(0.,base-skyLevel);
      float quiet=1.-smoothstep(.01,.14,signal);
      float detail=y-base;
      float mask=1.-smoothstep(.3,.72,y);
      float delta=fine.x*detail+fine.y*(base-m)+fine.z*(m-w)-fine.w*quiet*.44*detail;
      delta+=noise.w*(base-w)*.58-noise.z*quiet*(y-m)-sky.y*quiet*(y-m)*.47;
      delta+=sky.x*mask+sky.z*.63*signal*quiet+field.z*y*(1.-y)*1.8;
      delta-=sky.w*pow(max(0.,y-.48),2.)+field.x*clamp(w-skyLevel,-.09,.09)*quiet;
      vec3 d=b+delta-field.y*(wide-w)*quiet*.78;
      d-=noise.x*detail+noise.y*(b-close-detail);
      if(noise.x<0.||noise.y<0.) {
        vec3 raw=texture(original,uv).rgb-textureLod(original,uv,1.35).rgb;
        raw=clamp(raw,-.075,.075)*(1.-smoothstep(.01,.16,Y(s)))*.52;
        d-=min(0.,noise.x)*Y(raw)+min(0.,noise.y)*(raw-Y(raw));
      }
      float high=max(b.r,max(b.g,b.b)),low=min(b.r,min(b.g,b.b));
      d=adjust(d,color.x+color.y*low/max(.001,high)*smoothstep(0.,.09,y),color.z+.35*field.w,color.w);
      float excess=bias.x*max(0.,d.g-max(d.r,d.b));
      d+=excess*vec3(.715,-.285,.715);
      d+=bias.y*max(0.,b.r-b.g)*vec3(.53,-.16,.05);
      d+=bias.z*signal*vec3(.11,-.065,.16)+bias.w*quiet*vec3(.045,.004,-.018);
      d=transfer(clamp(selective(d),0.,1.),1)*newMix.x/max(.03,oldMix.x);

      vec3 t=s;
      if(any(notEqual(size,vec4(0)))||any(notEqual(star,vec4(0)))||field.w!=0.) {
        float p=Y(s),highpnt=max(p,max(max(peak(vec2(1,0)),peak(vec2(-1,0))),
                                  max(peak(vec2(0,1)),peak(vec2(0,-1)))));
        float wing=1.-p/max(.0001,highpnt);
        float weak=1.-smoothstep(.04,.5,highpnt);
        t*=(1.+size.y)*max(0.,1.+size.x*(.52+1.6*wing)-size.z*wing+.66*size.w*weak-.72*star.w*weak);
        t=adjust(t,star.x,star.y+.35*field.w,star.z);
      }
      if(hasRays) {vec2 ray=texture(rays,uv).rg;t+=ray.g-ray.r;}
      t=transfer(clamp(t,0.,1.),2)*newMix.y/max(.03,oldMix.y);
      if(recover.x>0.||recover.y>0.) {
        // A livello spento il raster esatto è vuoto. Stima provvisoria
        // dall'originale fino al prossimo calcolo del motore.
        vec3 raw=texture(original,uv).rgb;
        vec3 approx=max(vec3(0.),raw-textureLod(original,uv,1.55).rgb-.025);
        if(recover.x>0.) d=(raw-approx)*recover.x;
        if(recover.y>0.) t=approx*recover.y;
      }
      t+=blendLight(d,t,newMix)-blendLight(b,t,oldMix);
      vec3 composed=clamp(f+(d-b)+(t-s),0.,1.);
      vec3 tonedBase=transfer(clamp(d,0.,1.),0), total=transfer(composed,0);
      pixel=vec4(layer==0?total:layer==1?tonedBase:clamp(t+(total-composed)-(tonedBase-d),0.,1.),1.);
    }`;

  class Gpu {
    constructor(gl) {
      this.gl=gl;
      const pg=this.program=gl.createProgram();
      for(const [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]) {
        const sh=gl.createShader(type);
        gl.shaderSource(sh,src); gl.compileShader(sh); gl.attachShader(pg,sh); gl.deleteShader(sh);
      }
      gl.linkProgram(pg);
      if (!gl.getProgramParameter(pg,gl.LINK_STATUS)) {
        const errors=gl.getAttachedShaders(pg).map(s=>gl.getShaderInfoLog(s));
        gl.deleteProgram(pg);
        throw Error(errors.join('\n'));
      }
      gl.useProgram(pg);
      this.loc={};
      for(let i=0;i<gl.getProgramParameter(pg,gl.ACTIVE_UNIFORMS);i++) {
        const key=gl.getActiveUniform(pg,i).name;
        this.loc[key]=gl.getUniformLocation(pg,key);
      }
      this.tex=['whole','diffuse','stars','original','tones','rays'].map((name,i)=>{
        gl.uniform1i(this.loc[name],i);
        const tex=gl.createTexture();
        gl.activeTexture(gl.TEXTURE0+i);
        gl.bindTexture(gl.TEXTURE_2D,tex);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,i===1||i===3?gl.LINEAR_MIPMAP_LINEAR:gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
        return tex;
      });
    }
    upload(i,image) {
      const g=this.gl;
      g.activeTexture(g.TEXTURE0+i);
      g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,image);
      if (i===1||i===3) g.generateMipmap(g.TEXTURE_2D);
    }
    set(images,w,h) {
      // Bound the transient GPU footprint independently of the exact PNGs.
      const stage=surface(w,h);
      layers.forEach((name,i)=>{
        stage.drawImage(images[name],0,0,w,h);
        this.upload(i,stage.canvas);
      });
      stage.canvas.width=stage.canvas.height=1;
      this.gl.viewport(0,0,w,h);
      this.gl.uniform2f(this.loc.texel,1/w,1/h);
    }
    draw(state,j,split) {
      const gl=this.gl, u=this.loc;
      gl.uniform1i(u.layer,j); gl.uniform1f(u.split,split);
      gl.uniform1i(u.edited,!!state);
      gl.uniform1i(u.tonesOnly,!!state && !state.lut.flags[1] && !state.lut.flags[2] &&
        !Object.values(state.diff).some(v=>v.some(Boolean)));
      if(state) {
        const {diff,old,now,sky,lut,ray,recover}=state;
        for (const name in diff) if (u[name]) gl.uniform4fv(u[name],diff[name]);
        gl.uniform4fv(u.oldMix,old.mix); gl.uniform4fv(u.newMix,now.mix);
        gl.uniform1f(u.skyLevel,sky);
        gl.uniform2fv(u.recover,recover);
        gl.uniform3fv(u.lut,lut.flags);
        if(lut.flags.some(Boolean)) {
          gl.activeTexture(gl.TEXTURE4);
          gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,256,3,0,gl.RGBA,gl.UNSIGNED_BYTE,lut.table);
        }
        gl.uniform1i(u.hasRays,!!ray);
        if(ray) this.upload(5,ray);
      }
      gl.drawArrays(gl.TRIANGLES,0,3);
    }
    destroy() {
      for(const tex of this.tex) this.gl.deleteTexture(tex);
      this.gl.deleteProgram(this.program);
    }
  }

  // Canvas 2D usa una piramide più piccola durante il gesto. Gli originali
  // restano disponibili a piena risoluzione per il confronto e il ripristino.
  function softened(ctx,image,div) {
    const {width:w,height:h}=ctx.canvas;
    const small=surface(Math.max(1,Math.round(w/div)),Math.max(1,Math.round(h/div)));
    small.imageSmoothingQuality='high';
    small.drawImage(image,0,0,small.canvas.width,small.canvas.height);
    const result=raster(ctx,small.canvas);
    small.canvas.width=small.canvas.height=1;
    return result;
  }
  function sector(c,warm,cool) {
    const x=c[0]-.5*(c[1]+c[2]), y=.8660254*(c[1]-c[2]);
    if (Math.abs(x)+Math.abs(y)<1e-5) return;
    const h=(Math.atan2(y,x)*3/Math.PI+6)%6, i=Math.floor(h), j=(i+1)%6;
    const a=i<3?warm[i]:cool[i-3],b=j<3?warm[j]:cool[j-3];
    const gain=1+a+(b-a)*smooth(h-i);
    const angle=warm[3]*(1-smooth(Math.min(h,6-h)))+cool[3]*(1-smooth(Math.abs(h-3)));
    const u=Math.cos(angle)*x-Math.sin(angle)*y,v=Math.sin(angle)*x+Math.cos(angle)*y;
    const level=luma(c[0],c[1],c[2]);
    c[0]=.6666667*u; c[1]=-u/3+.57735*v; c[2]=-u/3-.57735*v;
    const offset=level-gain*luma(c[0],c[1],c[2]);
    for(let k=0;k<3;k++) c[k]=offset+gain*c[k];
  }
  function tint(c,sat,temp,bias) {
    const level=luma(c[0],c[1],c[2]);
    const r=c[0]*(.23*temp+.09*bias),g=-c[1]*.20*bias,b=c[2]*(-.23*temp+.09*bias);
    const offset=luma(r,g,b)+sat*level;
    c[0]+=(c[0]*sat+r-offset);
    c[1]+=(c[1]*sat+g-offset);
    c[2]+=(c[2]*sat+b-offset);
  }
  function value(data,i) { return luma(data[i],data[i+1],data[i+2])/255; }
  function combine(d,s,opts) {
    const gap=Math.max(.00001,1-d);
    const light=s*(1-opts[2]*d), extra=Math.max(0,light-.65*gap);
    return light-opts[3]*extra*extra/(.35*gap+extra);
  }
  class Cpu {
    constructor(ctx) { this.ctx=ctx; }
    set(images,w,h) {
      this.images=images;
      const [x,y]=fit(w,h,416);
      if(!this.small||this.small.canvas.width!==x||this.small.canvas.height!==y){
        if(this.small)this.small.canvas.width=this.small.canvas.height=1;
        this.small=surface(x,y);
        this.out=this.small.createImageData(x,y);
      }
      this.source=null;
      this.cache();
    }
    cache() {
      const ctx=this.small, {width:w}=ctx.canvas;
      const [f,d,s,o]=layers.map(k=>raster(ctx,this.images[k]));
      const near=softened(ctx,this.images.diffuse,2.6);
      const mid=softened(ctx,this.images.diffuse,7);
      const far=softened(ctx,this.images.diffuse,34);
      const raw=softened(ctx,this.images.original,2.6);
      const peak=new Float32Array(f.length/4);
      for(let i=0;i<peak.length;i++) {
        const j=i*4;
        peak[i]=Math.max(value(s,j),i%w?value(s,j-4):0,i%w<w-1?value(s,j+4):0,
          i>=w?value(s,j-4*w):0,i+w<peak.length?value(s,j+4*w):0);
      }
      this.source={f,d,s,o,near,mid,far,raw,peak};
    }
    preview(state,layer) {
      const {f,d,s,o,near,mid,far,raw,peak}=this.source;
      const {diff,old,now,sky:floor,lut,ray,recover}=state;
      const {fine,noise,sky,field,color,bias,warm,cool,size,star}=diff;
      const {flags,table}=lut;
      const rays=ray?raster(this.small,ray):null;
      const selective=warm.some(Boolean)||cool.some(Boolean);
      const showD=now.mix[0]/Math.max(.03,old.mix[0]);
      const showS=now.mix[1]/Math.max(.03,old.mix[1]);
      const out=this.out.data, c=[0,0,0], p=[0,0,0];
      if(!Object.values(diff).some(v=>v.some(Boolean)) && !flags[1]&&!flags[2]) {
        // Il ritocco dei soli toni globali richiede una lettura per canale.
        for(let i=0;i<f.length;i+=4) {
          for(let k=0;k<3;k++) {
            const j=i+k;
            const total=table[4*f[j]+k],base=table[4*d[j]+k];
            out[j]=layer===0?total:layer===1?base:total-base;
          }
          out[i+3]=255;
        }
        this.small.putImageData(this.out,0,0);
        return this.small.canvas;
      }
      for(let i=0;i<f.length;i+=4) {
        const y=value(d,i), close=value(near,i),m=value(mid,i),w=value(far,i);
        const signal=Math.max(0,close-floor),quiet=1-smooth((signal-.01)/.13);
        const detail=y-close;
        let delta=fine[0]*detail+fine[1]*(close-m)+fine[2]*(m-w)-fine[3]*quiet*.44*detail;
        delta+=noise[3]*(close-w)*.58-noise[2]*quiet*(y-m)-sky[1]*quiet*(y-m)*.47;
        delta+=sky[0]*(1-smooth((y-.3)/.42))+sky[2]*.63*signal*quiet+field[2]*y*(1-y)*1.8;
        delta-=sky[3]*Math.max(0,y-.48)**2+field[0]*Math.max(-.09,Math.min(.09,w-floor))*quiet;
        const st=value(s,i),hi=peak[i/4],wing=1-st/Math.max(.0001,hi),weak=1-smooth((hi-.04)/.46);
        const factor=(1+size[1])*Math.max(0,1+size[0]*(.52+1.6*wing)-size[2]*wing+.66*size[3]*weak-.72*star[3]*weak);
        const rawY=value(o,i)-value(raw,i);
        for(let k=0;k<3;k++) {
          const j=i+k;
          c[k]=d[j]/255+delta-field[1]*(far[j]/255-w)*quiet*.78-
            noise[0]*detail-noise[1]*((d[j]-near[j])/255-detail);
          if(noise[0]<0||noise[1]<0) {
            const restore=Math.min(0,noise[0])*rawY+Math.min(0,noise[1])*((o[j]-raw[j])/255-rawY);
            c[k]-=Math.max(-.075,Math.min(.075,restore))*(1-smooth((st-.01)/.15))*.52;
          }
          p[k]=s[j]/255*factor;
        }
        const high=Math.max(1,d[i],d[i+1],d[i+2]),low=Math.min(d[i],d[i+1],d[i+2]);
        tint(c,color[0]+color[1]*low/high*smooth(y/.09),color[2]+.35*field[3],color[3]);
        const excess=bias[0]*Math.max(0,c[1]-Math.max(c[0],c[2]));
        c[0]+=.715*excess; c[1]-=.285*excess; c[2]+=.715*excess;
        const red=bias[1]*Math.max(0,d[i]-d[i+1])/255;
        c[0]+=.53*red+.11*bias[2]*signal+.045*bias[3]*quiet;
        c[1]+=-.16*red-.065*bias[2]*signal+.004*bias[3]*quiet;
        c[2]+=.05*red+.16*bias[2]*signal-.018*bias[3]*quiet;
        if(selective) sector(c,warm,cool);
        tint(p,star[0],star[1]+.35*field[3],star[2]);
        for(let k=0;k<3;k++) {
          const j=i+k;
          let b=clamp(c[k]),t=clamp(p[k]+(rays?(rays[i+1]-rays[i])/255:0));
          if(flags[1]) b=table[1024+4*Math.round(b*255)+k]/255;
          if(flags[2]) t=table[2048+4*Math.round(t*255)+k]/255;
          b*=showD; t*=showS;
          if(recover[0]||recover[1]) {
            const approx=Math.max(0,(o[j]-raw[j])/255-.025);
            if(recover[0]) b=(o[j]/255-approx)*recover[0];
            if(recover[1]) t=approx*recover[1];
          }
          t+=combine(b,t,now.mix)-combine(d[j]/255,t,old.mix);
          const total=clamp((f[j]-d[j]-s[j])/255+b+t);
          const final=flags[0]?table[Math.round(total*255)*4+k]/255:total;
          const base=flags[0]?table[Math.round(clamp(b)*255)*4+k]/255:b;
          out[j]=255*(layer===0?final:layer===1?base:t+(final-total)-(base-b));
        }
        out[i+3]=255;
      }
      this.small.putImageData(this.out,0,0);
      return this.small.canvas;
    }
    draw(state,j,split,held=false) {
      const {width:w,height:h}=this.ctx.canvas;
      let image=state?this.preview(state,j):this.images[layers[j]];
      if(held&&!state&&j!==3) {
        // The previous DOM images have been released. The small CPU cache
        // still holds the unsuppressed pixels for a drag back to zero.
        this.out.data.set([this.source.f,this.source.d,this.source.s][j]);
        this.small.putImageData(this.out,0,0);
        image=this.small.canvas;
      }
      this.ctx.drawImage(image,0,0,w,h);
      if(split>0 && j!==3) {
        this.ctx.save(); this.ctx.beginPath();
        this.ctx.rect(0,0,Math.round(w*split),h); this.ctx.clip();
        this.ctx.drawImage(this.images.original,0,0,w,h);
        this.ctx.restore();
      }
    }
    destroy() { this.images=this.out=this.source=this.small=null; }
  }

  window.SkyPreview=class SkyPreview {
    constructor(canvasDOM) {
      this.canvas=canvasDOM;
      let gl;
      try {
        gl=canvasDOM.getContext('webgl2',{alpha:false,antialias:false,depth:false,
          stencil:false,preserveDrawingBuffer:true,powerPreference:'low-power'});
      } catch (_) { gl=null; }
      this.backend=gl?new Gpu(gl):new Cpu(canvasDOM.getContext('2d'));
      this.lost=e=>{ e.preventDefault(); this.suspended=true; };
      this.restored=()=>{
        try {
          const last=this.last;
          this.backend=new Gpu(gl);
          this.suspended=false;
          if(this.images) this.setImages(this.images,this.latest);
          if(last) this.draw(...last);
        } catch(error) { this.suspended=true; console.warn(error); }
      };
      if(gl) {
        canvasDOM.addEventListener('webglcontextlost',this.lost);
        canvasDOM.addEventListener('webglcontextrestored',this.restored);
      }
    }
    setImages(images,baseOptions={},greenOnly=false) {
      if(!this.canvas) return;
      this.latest=baseOptions;
      // Reuse only the already uploaded textures or the small software
      // cache. Keep no extra ImageBitmap, TIFF or full-size image alive.
      this.held=greenOnly&&!this.suspended&&this.images&&
        (baseOptions.advanced?.suppress_green||0)>(this.base.advanced?.suppress_green||0);
      if(this.held) {
        this.images=images;
        if(this.backend instanceof Cpu)this.backend.images=images;
        this.last=[baseOptions];
        return;
      }
      const img=images.final;
      // Full-size comparison and final display use the original PNG elements.
      // Keep mobile drags small enough even for the software renderer.
      const limit=Math.min(1024,Math.max(512,Math.round(innerWidth*1.35)));
      const [w,h]=fit(img.naturalWidth||img.width,img.naturalHeight||img.height,limit);
      if(this.canvas.width!==w) this.canvas.width=w;
      if(this.canvas.height!==h) this.canvas.height=h;
      this.images=images;
      this.base=JSON.parse(JSON.stringify(baseOptions||{}));
      this.measured=measure(images,w,h);
      this.old=params(this.base,this.measured.sky);
      this.rayCtx=null;
      if(!this.suspended) this.backend.set(images,w,h);
      this.draw(this.base);
    }
    draw(options,layer='final',split=null) {
      if(!this.images) return;
      options=options||this.base;
      this.last=[options,layer,split];
      if(this.suspended) return;
      let j=Math.max(0,layers.indexOf(layer));
      const position=split==null?0:clamp(split);
      if(position>=1) j=3;
      let state=null;
      if(j!==3 && options!==this.base) {
        const {old,base,measured}=this;
        const now=params(options,measured.sky);
        const diff=relative(old,now);
        const lut=toneTable(base,options);
        if(lut.flags.some(Boolean)||Object.values(diff).some(v=>v.some(Boolean))) {
          let ray=null;
          if(diff.spike.some(Boolean)&&(old.spike[0]||now.spike[0])) {
            if(!this.rayCtx) this.rayCtx=surface(...fit(this.canvas.width,this.canvas.height,
              this.backend instanceof Cpu ? 416 : 800));
            ray=rays(this.rayCtx,measured.peaks,old.spike,now.spike);
          }
          const recover=[!old.mix[0]?now.mix[0]:0,
            !old.mix[1]||!old.size[1]?now.mix[1]*now.size[1]:0];
          state={diff,old,now,lut,ray,recover,sky:measured.sky};
        }
      }
      this.backend.draw(state,j,position,this.held);
    }
    destroy() {
      if(!this.canvas) return;
      this.canvas.removeEventListener('webglcontextlost',this.lost);
      this.canvas.removeEventListener('webglcontextrestored',this.restored);
      this.backend.destroy();
      this.images=this.last=this.rayCtx=this.canvas=this.backend=null;
    }
  };
})();
