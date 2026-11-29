# project
wav to nfs converter for nes. vibecoded fully and uploaded this, because there's currently no one way exists to do this. 
let me update any changes in future.
update 1: actual code uploaded. this is focused on python software and explictly tested and ran on linux mint myself. others who want this on other os can fork and change based on the os needed.
step by step:

step 1: download the python code, rename to wav2nsf.py if name got altered.
<save to a new folder if needed; you can directly run on downloads folder too>
step 2: add the .wav file which you want to convert into nes compitable nfs file(sliced into dpcm chunks and stithed together)
step 3: right click on the foler where this file is saved and right click and select "open in terminal".
step 4: on terminal, run this code:
python3 wav2nsf.py song_name.wav output_file_name.nsf 
rename "song_name" to what's the name of targetted wav file. rename "output_file_name" into whatever name you want.
thanks for using this software. have a nice day. 
