#!/usr/bin/env bash
# Reel orgánico de feed — ML Reprosport. Uso: bash render.sh  (música + polvo + luces; genera ml_reel_feed_camioneta.mp4 + frames de control)
set -euo pipefail
cd "$(dirname "$0")"
FONT=assets/Montserrat-SemiBold.ttf
BG=assets/fondo-hilux.webp
LOGO=assets/logo-ml.png
OUT=ml_reel_feed_camioneta.mp4
MUSIC=../placa-hilux/assets/audio/rock-it-rock-trailer-promo.mp3
MUSIC_START=13.36   # fragmento con golpes justo en 3.5 s y 6.7 s (cambios de frase)
FX=$(mktemp -d)
node fx.js "$FX"    # capa de polvo + guiños de luces (sigue el mismo zoom)
FS=72          # tamaño de texto
TY=345         # borde superior del texto (centro visual ≈ 380 px)

# posición de "Otra " (blanco) + "respuesta." (rojo) centradas como una sola frase
read XO XR < <(python3 - "$FONT" "$FS" <<'PY'
import sys; from PIL import ImageFont
f=ImageFont.truetype(sys.argv[1],int(sys.argv[2]))
a=f.getlength("Otra "); b=f.getlength("respuesta.")
x0=(1080-(a+b))/2; print(round(x0), round(x0+a))
PY
)

# fade de entrada 0.25 s / salida 0.2 s
A() { echo "if(lt(t,$1),0,if(lt(t,$1+0.25),(t-$1)/0.25,if(lt(t,$2-0.2),1,if(lt(t,$2),($2-t)/0.2,0))))"; }
A3="if(lt(t,6.7),0,if(lt(t,6.95),(t-6.7)/0.25,1))"
TXT="fontfile=$FONT:fontsize=$FS:fontcolor=white:shadowcolor=black@0.6:shadowx=0:shadowy=3"

ffmpeg -y -loglevel error -i "$BG" -i "$LOGO" -framerate 30 -i "$FX/%04d.png" -ss $MUSIC_START -t 10 -i "$MUSIC" -filter_complex "
 [0:v]scale=4320:7680:flags=lanczos,
      zoompan=z='1+0.08*on/299':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=300:s=1080x1920:fps=30,setsar=1[base];
 color=black:s=1080x1920:r=30:d=10,format=rgba,
      geq=r=0:g=0:b=0:a='if(lt(Y,900),225*pow(1-Y/900,1.25),0)+if(gt(Y,1250),215*pow((Y-1250)/670,0.95),0)+130*exp(-(pow((X-540)/300,2)+pow((Y-1585)/95,2)))'[grad];
 [base][2:v]overlay=format=auto[fx];
 [fx][grad]overlay=format=auto[g];
 [1:v]scale=260:-1:flags=lanczos,format=rgba,colorchannelmixer=aa=0.9[logo];
 [g][logo]overlay=x=(W-w)/2:y=H-300-h[l];
 [l]drawtext=$TXT:text='Misma camioneta.':x=(w-text_w)/2:y=$TY:alpha='$(A 0.3 3.3)',
    drawtext=$TXT:text='Misma mecánica.':x=(w-text_w)/2:y=$TY:alpha='$(A 3.5 6.5)',
    drawtext=$TXT:text='Otra ':x=$XO:y=$TY:alpha='$A3',
    drawtext=fontfile=$FONT:fontsize=$FS:fontcolor=0xE10600:shadowcolor=black@0.6:shadowx=0:shadowy=3:text='respuesta.':x=$XR:y=$TY:alpha='$A3',
    format=yuv420p[v];
 [3:a]afade=t=in:st=0:d=0.1,afade=t=out:st=9.2:d=0.8,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]" \
 -map "[v]" -map "[a]" -t 10 -r 30 -c:v libx264 -profile:v high -crf 17 -preset slow -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart "$OUT"
rm -rf "$FX"

for t in 2 5 8.5; do ffmpeg -y -loglevel error -ss $t -i "$OUT" -frames:v 1 "control_${t}s.png"; done
ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames:format=duration -of default=nw=1 "$OUT"
