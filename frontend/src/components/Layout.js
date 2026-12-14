import React, { useMemo, useState } from 'react';
import { ThemeProvider } from '@mui/material/styles';
import { Alert, Box, CssBaseline, Drawer, Toolbar, Typography, IconButton, useMediaQuery } from '@mui/material';
import LightModeOutlined from '@mui/icons-material/LightModeOutlined';
import DarkModeOutlined from '@mui/icons-material/DarkModeOutlined';
import MenuRounded from '@mui/icons-material/MenuRounded';
import ShieldOutlined from '@mui/icons-material/ShieldOutlined';
import Inbox from './Inbox';
import Sidebar from './Sidebar';
import getTheme from '../theme/theme';
import { useAccount } from '../session';

export default function Layout({ children }) {
  const { error } = useAccount();
  const [dark, setDark] = useState(() => localStorage.getItem('sentinel-theme') !== 'light');
  const theme = useMemo(() => getTheme(dark ? 'dark' : 'light'), [dark]);
  const wide = useMediaQuery(theme.breakpoints.up('md'));
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return <ThemeProvider theme={theme}>
    <CssBaseline />
    <Box sx={{ display: 'flex', minHeight: '100vh' }}>
      <Drawer variant={wide ? 'permanent' : 'temporary'} open={wide || open} onClose={close}
        sx={{ width: wide ? 226 : 0, flexShrink: 0, '& .MuiDrawer-paper': { width: 226 } }}>
        <Sidebar close={close} />
      </Drawer>
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Toolbar sx={{ borderBottom: 1, borderColor: 'divider', gap: .75, bgcolor: 'background.paper' }}>
          {!wide && <IconButton aria-label="Open navigation" onClick={() => setOpen(true)}><MenuRounded /></IconButton>}
          <ShieldOutlined color="primary" fontSize="small" />
          <Typography noWrap variant="body2" fontWeight={600} sx={{ flex: 1 }}>{wide ? 'Security operations' : 'SentinelOps'}</Typography>
          <IconButton aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'} onClick={() => {
            localStorage.setItem('sentinel-theme', dark ? 'light' : 'dark');
            setDark(!dark);
          }}>{dark ? <LightModeOutlined /> : <DarkModeOutlined />}</IconButton>
          <Inbox />
        </Toolbar>
        <Box component="main" sx={{ maxWidth: 1600, mx: 'auto', p: { xs: 1.75, sm: 3, lg: 4 }, overflowX: 'auto' }}>
          {error && <Alert severity="error">{error}</Alert>}
          {children}
        </Box>
      </Box>
    </Box>
  </ThemeProvider>;
}
