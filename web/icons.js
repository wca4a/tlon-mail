const strokes={
 menu:'M3 6h18M3 12h18M3 18h18',
 chevron:'m9 5 7 7-7 7',back:'m15 5-7 7 7 7',
 swap:'m7 9 5-5 5 5m0 6-5 5-5-5',
 down:'m5 9 7 7 7-7',
 check:'m4 12 5 5L20 6', close:'M6 6l12 12M18 6 6 18',
 plus:'M12 4v16M4 12h16', search:'M16 16l5 5 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
 inbox:'M3 13 6.5 4h11l3.5 9v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 13h5l1.5 3h5l1.5-3h5',
 compose:'M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7 M17.5 3.5a2.12 2.12 0 0 1 3 3L12 15l-4 1 1-4z',
 draft:'M5 5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2zM13 3v6h6M9 12h6M9 16h5',
 send:'M21 3 3 10l7 4 4 7zM10 14 21 3',
 archive:'M3 4h18v4H3zM5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M10 12h4',
 restore:'M3 4h18v4H3zM5 8v11a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8M9 14l3-3 3 3m-3-3v6',
 mail:'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm-1 2 9 7 9-7',
 read:'M3 10l9-7 9 7v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM3 10l9 6 9-6',
 stamp:'M3 3h3a2 2 0 0 0 4 0h4a2 2 0 0 0 4 0h3v3a2 2 0 0 0 0 4v4a2 2 0 0 0 0 4v3h-3a2 2 0 0 0-4 0h-4a2 2 0 0 0-4 0H3v-3a2 2 0 0 0 0-4v-4a2 2 0 0 0 0-4zM8 8h8v8H8z',
 settings:'M4 7h3m4 0h9M4 17h9m4 0h3M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0m6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 copy:'M9 9h11v12H9zM5 16H3V3h12v2',
 reply:'M9 5 2 11l7 6v-4c7 0 10 1 13 6-1-8-4-10-13-10z',
 refresh:'M20.5 7A9 9 0 1 0 21 15M21 3v5h-5',
 edit:'m4 15 12-12 5 5L9 20l-6 1zM14 5l5 5',
 download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
 trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 spark:'M10 4c0 6-2 8-8 8 6 0 8 2 8 8 0-6 2-8 8-8-6 0-8-2-8-8ZM19 2v6m-3-3h6',
 shield:'M12 2l8 3v6c0 5-3 8-8 11-5-3-8-6-8-11V5zM8 12l3 3 5-6',
 airplane:'M4 12h16m-6-6 6 6-6 6',
 filter:'M3 5h18l-7 8v6l-4 2v-8z',
 person:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2',
};
function icon(key,size=18){
 return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="'+strokes[key]+'"/></svg>';
}
function stamp(size=52){
 return '<svg aria-hidden="true" width="'+size+'" height="'+(size*1.12)+'" viewBox="0 0 68 76" fill="none"><rect x="3" y="3" width="62" height="70" stroke="#275bd3" stroke-width="5" stroke-dasharray="4 2"/><rect x="5" y="5" width="58" height="66" fill="#275bd3"/><rect x="9" y="9" width="50" height="58" stroke="white" stroke-width=".8"/><g stroke="#fff" stroke-width="1.4"><path d="M15 26h38v25H15zM15 26l19 15 19-15M15 51l14-14M39 37l14 14"/><path d="M14 18h9m22 0h9"/></g><text x="34" y="21" text-anchor="middle" fill="white" font-size="8" font-family="monospace">T L O N</text><text x="34" y="62" text-anchor="middle" fill="white" font-size="8" font-family="monospace">50¢</text></svg>'
}
