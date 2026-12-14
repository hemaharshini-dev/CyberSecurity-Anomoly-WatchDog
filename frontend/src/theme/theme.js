import { createTheme } from '@mui/material/styles';

export default function getTheme(mode) {
  const dark = mode === 'dark';
  return createTheme({
    palette: {
      mode,
      primary: { main: dark ? '#57e1ca' : '#006d63' },
      secondary: { main: dark ? '#92adff' : '#3e57af' },
      error: { main: dark ? '#ff8094' : '#be284c' },
      warning: { main: dark ? '#ffc16d' : '#925100' },
      background: { default: dark ? '#090f1c' : '#f2f5fa', paper: dark ? '#111c2e' : '#fff' },
      text: { primary: dark ? '#edf3fd' : '#15233a', secondary: dark ? '#9bacc5' : '#536580' },
      divider: dark ? '#243247' : '#dde4ef'
    },
    shape: { borderRadius: 12 },
    typography: {
      fontFamily: '"Segoe UI", Ubuntu, system-ui, sans-serif',
      h4: { fontSize: '1.7rem', fontWeight: 700, letterSpacing: '-.035em' },
      h6: { fontSize: '1rem', fontWeight: 650 },
      button: { textTransform: 'none', fontWeight: 600 },
      overline: { letterSpacing: '.14em', fontWeight: 700, fontSize: '.66rem' }
    },
    components: {
      MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
      MuiCard: { defaultProps: { variant: 'outlined' } },
      MuiButton: { defaultProps: { disableElevation: true } },
      MuiTableCell: { styleOverrides: { head: { fontWeight: 650, whiteSpace: 'nowrap' } } }
    }
  });
}
