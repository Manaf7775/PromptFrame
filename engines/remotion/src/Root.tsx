import React from "react";
import { Composition } from "remotion";
import { StudioStarter } from "./StudioStarter";

export const RemotionRoot: React.FC = () => (
  <>
    {/* Vertical 1080x1920 @ 30 fps, 5 s. Duplicate with other presets from config/presets. */}
    <Composition id="StudioStarter" component={StudioStarter} durationInFrames={150} fps={30} width={1080} height={1920}
      defaultProps={{ title: "Remotion is ready", values: [32, 58, 41, 77, 93] }} />
  </>
);
