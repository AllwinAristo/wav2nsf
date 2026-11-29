# project
wav to nfs converter for nes. inspired by 2-in-1 street dance + hit mouse nes rom. this rom uses original audio clip of famous ddr songs by slice a song into multiple dpcm file and stitch them together to create the illusion of nes playing actual song; but it just playing 1 bit dpcm file :D and this software uses similar approach but this version only do full 33khz now:( so length for a full song here is limited! around 4 mins!



--------------------------------------------------------------------------------------------------------------------
vibecoded fully and uploaded this, because there's currently no one way exists to do this. 
let me update any changes in future.
update 1: actual code uploaded. this is focused on python software and explictly tested and ran on linux mint myself. others who want this on other os can fork and change based on the os needed.
step by step:

step 1: download the "wav2nfs.py" python code, rename to wav2nsf.py if name got altered.
<save to a new folder if needed and attach the wav file needed to get converted; you can directly run on downloads folder too but has to paste the wav file needed to convert there too!!!! which would be messy!!>
step 2: add the .wav file which you want to convert into nes compitable nfs file
step 3: right click on the foler where this file is saved and right click and select "open in terminal".
step 4: on terminal, run this code:
python3 wav2nsf.py song_name.wav output_file_name.nsf 
rename "song_name" to what's the name of targetted wav file. rename "output_file_name" into whatever name you want.
the software would slice your wav file into dpcm chunks and stitched together as one nfs audio file.

worked on famistudio but you have to adjust seconds on the options that displays while opening famistudio or the application won't play full song!!
thanks for using this software. have a nice day. 
