# Quick start

1. **Download** the repository (Code → Download ZIP, or `git clone https://github.com/Manaf7775/PromptFrame.git`) and unpack it anywhere you can write, for example `Documents\PromptFrame`. Spaces in the path are fine.
2. **Open a terminal in that folder**: click the address bar in File Explorer, type `cmd`, press Enter.
3. Run `studio setup --minimal`. Read the list, type `y`. It downloads about 1 GB, so allow 5 to 20 minutes.
4. Run `studio doctor`. Every line should say OK.
5. Run `studio demo stickman`. It prints the path of a finished sample MP4. Open it.
6. Install [Claude Code](https://code.claude.com/docs/en/setup) if you do not have it, then run `claude` **in the same folder** and sign in.
7. Ask for a video:

   > Make a 25-second vertical video about how a zip fastener holds. Playful, with captions.

Claude says which choices it made, builds a preview, checks it and renders the final file to `workspace\exports`. It may ask for permission to run commands; the `studio` commands are the ones it needs.

**To change something**, just say it: "Make the opening faster and use a female voice."
**To continue later**, open Claude Code in the same folder and say "continue my zip video".

If a step fails, see [Troubleshooting](TROUBLESHOOTING.md).
