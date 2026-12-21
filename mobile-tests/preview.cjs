/* Run with Node + Playwright and local Chromium. No server, no network. */
'use strict';
const {chromium}=require('playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
(async()=>{
  for (const gpu of [true,false]) {
    const browser=await chromium.launch({
      executablePath:process.env.CHROMIUM || '/usr/bin/chromium',
      args:gpu?['--enable-unsafe-swiftshader','--use-angle=swiftshader']:['--disable-gpu','--disable-webgl']
    });
    try {
      const page=await browser.newPage();
      await page.addScriptTag({path:path.resolve(__dirname,'../mobile-app/web/preview.js')});
      const result=await page.evaluate(async()=>{
        const w=256,h=144;
        const surface=()=>{
          const c=document.createElement('canvas');
          c.width=w;c.height=h;
          return c.getContext('2d',{willReadFrequently:true});
        };
        const target=surface(), renderer=new SkyPreview(document.createElement('canvas'));
        const render=async(fn)=>{
          const c=surface(),img=new Image();
          fn(c);img.src=c.canvas.toDataURL();await img.decode();
          return img;
        };
        const diffuse=await render(c=>{
          for(let y=0;y<h;y++)for(let x=0;x<w;x++){
            const l=8+62*y/h+8*Math.sin(x*y/11)+5*Math.sin(x/6);
            c.fillStyle='hsl('+Math.floor(x/w*360)+',60%,'+l+'%)';c.fillRect(x,y,1,1);
          }
        });
        const stars=await render(c=>{
          c.fillStyle='black';c.fillRect(0,0,w,h);
          for(let i=0;i<38;i++){
            const x=13*i%w,y=19*i%h;
            const g=c.createRadialGradient(x,y,0,x,y,4);
            g.addColorStop(0,i===5?'white':(i%2?'#8f999f':'#eec7aa'));
            g.addColorStop(1,'#00000000');
            c.fillStyle=g;c.fillRect(x-4,y-4,9,9);
          }
        });
        const final=await render(c=>{
          c.drawImage(diffuse,0,0);c.globalCompositeOperation='lighter';c.drawImage(stars,0,0);
        });
        const original=await render(c=>{
          c.fillStyle='#132742';c.fillRect(0,0,w,h);
          c.fillStyle='teal';c.fillRect(0,0,w,h/2);
        });
        const images={final,diffuse,stars,original};
        const read=img=>{
          target.drawImage(img,0,0);
          return target.getImageData(0,0,w,h).data;
        };
        const base={deconvolution:true,denoise_luma:.7,denoise_chroma:.8,
          finish:{gamma:1.04},advanced:{star_light:90}};
        renderer.setImages(images,base);
        const draw=(options,layer,split)=>{
          renderer.draw(options,layer,split);
          return read(renderer.canvas);
        };
        const diff=(a,b)=>a.reduce((n,x,i)=>n+Math.abs(x-b[i]),0);
        const errors=[];
        const originalBytes=read(original),current=read(final);
        for (const [layer,img] of Object.entries(images)) {
          const expected=read(img);
          if(diff(draw(JSON.parse(JSON.stringify(base)),layer),expected)) errors.push('base '+layer);
          const split=draw(base,layer,.5);
          if(split.some((v,i)=>v!==((i/4%w<w/2)?originalBytes[i]:expected[i]))) errors.push('split '+layer);
        }
        const variants=[
          {noise_amount:.1},{deconv_detail:.99},{sharpen:.4},{finish:{gamma:1.3}},
          {denoise_luma:.2},{denoise_chroma:.2},{deconv_stars:.1},{sky_transition:1},
          {deconvolution:false},{gradient:false},{neutralize:false},{stellar_balance:true},
          {dense_stars:true},{star_reduction:.42},{contrast:.8},{stretch:.6},{boost_signal:.6},
          {saturation:.7},{galaxy_tint:.6},{artificial_spikes:.8},{halpha_color:.6},
          {sky_warmth:.3},{shape_correction:.5},{mosaic_strength:.5},{sky_cleanup:.4},
          {diffuse_finish:{rgb:[33,65,155,194]}},{stars_finish:{red:[38,77,142,201]}},
          ...Object.entries({star_size:60,stars_opacity:60,star_color:40,halo_reduction:80,
            blend:'screen',color_gain:120,temperature:80,tint:40,red_hue:15,
            sat_cyan:40,spike_strength:90,sky_target:40,preserve_faint:90,star_threshold:125,
            diffuse_opacity:70,protect_lights:90,star_light:40,protect_stars:65,star_temperature:40,star_tint:50,
            sky_softness:80,faint_lift:70,highlights:80,local_small:60,local_medium:50,vibrance:75,
            suppress_green:50,sat_red:-60,sat_yellow:80,sat_blue:70,sat_green:-50,sat_magenta:60,cyan_hue:-15,
            grid_scale:145,gradient_protect:40,preserve_texture:70,noise_scale:140,sky_denoise:50,
            psf_scale:135,ring_guard:50,deconv_threshold:70,regularization:160,
            fine_detail:70,medium_detail:80,large_detail:70,local_large:50})
            .map(([k,v])=>({advanced:{...base.advanced,[k]:v}}))
        ];
        for (const variant of variants) {
          const edited={...base,...variant};
          if(!diff(draw(edited,'final'),current)) errors.push('unchanged '+JSON.stringify(variant));
          if(diff(draw(edited,'original'),originalBytes)) errors.push('mutated original');
        }
        if(diff(draw(base),current)) errors.push('reset failed');
        const blank=await render(c=>{c.fillStyle='black';c.fillRect(0,0,w,h);});
        if(diff(draw({advanced:{star_light:0}},'stars'),read(blank))) errors.push('mute failed');
        renderer.setImages({...images,stars:blank,final:diffuse,original:final},{advanced:{stars_opacity:0}});
        if(!diff(draw({advanced:{stars_opacity:100}},'stars'),read(blank))) errors.push('unmute failed');
        renderer.setImages(images,{advanced:{spike_strength:90}});
        for(const [k,v] of [['spike_length',160],['spike_angle',45],['spike_threshold',100]]) {
          if(!diff(draw({advanced:{spike_strength:90,[k]:v}}),current)) errors.push(k);
        }
        const gl=!!renderer.canvas.getContext('webgl2');
        if(gl && renderer.canvas.getContext('webgl2').getError()) errors.push('WebGL error');
        renderer.destroy();renderer.destroy();
        return {gl,errors};
      });
      console.log(result);
      assert.equal(result.gl,gpu);assert.deepEqual(result.errors,[]);
    } finally {await browser.close();}
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
