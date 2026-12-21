import React from 'react';

// Original silhouettes and detail strokes on the sticker library's 200-unit canvas.
const drawings: Record<string, [string, string, string]> = {
  carrot: [
    '#ff913d',
    'M25 176L84 48Q135 28 150 111Z',
    'M103 55L107 13M126 67L163 21M143 88L184 72M69 85L89 99M54 121L67 131',
  ],
  laptop: [
    '#75cef5',
    'M33 139V36H167V139L189 164H11L33 139Z',
    'M33 139H167M75 78L57 92L75 106M125 78L143 92L125 106M109 67L91 117',
  ],
  wallet: ['#f8bb50', 'M25 60L142 21V60H175V167H25Z', 'M25 60H142M175 91H122V134H175M141 112H144'],
  dumbbell: [
    '#a9a2ef',
    'M15 75H47V125H15ZM47 49H75V151H47ZM75 90H125V110H75ZM125 49H153V151H125ZM153 75H185V125H153Z',
    'M60 66V79M139 66V79',
  ],
  paw: [
    '#ffab86',
    'M36 152Q28 130 74 96Q100 73 126 96Q172 130 164 152Q156 180 100 161Q44 180 36 152ZM19 80a15 21 0 1 0 30 0a15 21 0 1 0 -30 0M58 48a16 23 0 1 0 32 0a16 23 0 1 0 -32 0M110 48a16 23 0 1 0 32 0a16 23 0 1 0 -32 0M151 80a15 21 0 1 0 30 0a15 21 0 1 0 -30 0',
    '',
  ],
  suitcase: [
    '#6fd9b6',
    'M28 55H172V161H28Z',
    'M75 55V26H125V55M62 55V161M138 55V161M49 165V178M151 165V178',
  ],
  house: ['#ffad77', 'M14 94L100 19L186 94H163V173H37V94Z', 'M79 173V111H121V173M91 70H109'],
  lipstick: [
    '#ff628d',
    'M73 104V53Q73 40 127 14V104H143V177H57V104Z',
    'M57 104H143M57 127H143M73 60L127 34',
  ],
  gamepad: [
    '#ac98ff',
    'M48 49Q26 49 14 142Q12 185 66 134H134Q188 185 186 142Q174 49 152 49Z',
    'M43 93H83M63 73V113M133 102H136M151 83H154',
  ],
  comic: ['#ffe163', 'M18 33H182V139H98L48 178L55 139H18Z', 'M62 70L77 109L99 64L123 109L140 70'],
  clapper: [
    '#9ecfff',
    'M22 79L16 48L159 13L166 44L22 79H178V174H22Z',
    'M22 107H178M49 40L70 66M94 30L115 55M65 138H135',
  ],
  bottle: [
    '#86dfea',
    'M78 16H122V56Q152 71 152 98V177H48V98Q48 71 78 56Z',
    'M78 41H122M48 104H152M48 144H152',
  ],
  plant: [
    '#81d483',
    'M50 110H150L132 177H68ZM100 100Q29 104 25 35Q97 34 100 100ZM101 88Q97 19 175 19Q174 87 101 88Z',
    'M100 110V88M50 129H150',
  ],
  plane: [
    '#8dd6ff',
    'M89 35Q100 1 111 35L117 76L186 114V132L118 113L114 151L139 172V183L100 174L61 183V172L86 151L82 113L14 132V114L83 76Z',
    'M94 55H106',
  ],
};

function icon(fill: string, outline: string, detail: string) {
  return (
    <g stroke="#1b1b1b" strokeWidth={8} strokeLinejoin="round" strokeLinecap="round">
      <path fill={fill} d={outline} />
      {detail && <path fill="none" d={detail} />}
    </g>
  );
}

export const subjectIcons = Object.fromEntries(
  Object.entries(drawings).map(([key, drawing]) => [key, () => icon(...drawing)]),
);
export const customIcon = (path: string) => icon('#ffcd60', path, '');
