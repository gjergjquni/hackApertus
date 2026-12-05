import React from 'react';
import {Composition} from 'remotion';
import {Demo} from './Demo';
import timeline from './data/timeline.json';

export const Root: React.FC = () => (
  <Composition id="Demo" component={Demo} durationInFrames={Math.round(timeline.total * timeline.fps)} fps={timeline.fps} width={1920} height={1080} defaultProps={{withAudio: true}} />
);
