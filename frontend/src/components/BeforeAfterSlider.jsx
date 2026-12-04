import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { MoveHorizontal } from 'lucide-react';

export default function BeforeAfterSlider({ 
  image, 
  filterClass = "blur-[2px] brightness-[0.95]", 
  autoPlay = false,
  className = "",
  beforeImage,
  afterImage,
  imageClass = "h-full object-cover",
  originalW,
  originalH,
  initialPosition = 50,
  eager = false,
  showResolution = false
}) {
  const [position, setPosition] = useState(autoPlay ? 50 : initialPosition);
  const [isHovered, setIsHovered] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [containerWidth, setContainerWidth] = useState(0);
  const containerRef = useRef(null);

  const [imgDimensions, setImgDimensions] = useState({
    originalW: originalW || 0,
    originalH: originalH || 0,
    enhancedW: originalW ? originalW * 2 : 0,
    enhancedH: originalH ? originalH * 2 : 0
  });

  useEffect(() => {
    if (originalW) {
      setImgDimensions(prev => ({
        ...prev,
        originalW,
        originalH,
        enhancedW: originalW * 2,
        enhancedH: originalH * 2
      }));
    }
  }, [originalW, originalH]);

  const handleBeforeLoad = (e) => {
    const { naturalWidth, naturalHeight } = e.target;
    if (naturalWidth) {
      setImgDimensions(prev => ({
        ...prev,
        originalW: naturalWidth,
        originalH: naturalHeight,
        enhancedW: prev.enhancedW || (naturalWidth * 2),
        enhancedH: prev.enhancedH || (naturalHeight * 2)
      }));
    }
  };

  const handleAfterLoad = (e) => {
    const { naturalWidth, naturalHeight } = e.target;
    if (naturalWidth) {
      setImgDimensions(prev => ({
        ...prev,
        enhancedW: naturalWidth,
        enhancedH: naturalHeight
      }));
    }
  };

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver(entries => {
      setContainerWidth(entries[0].contentRect.width);
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  // Auto-play: drives the DOM directly (no React re-render per frame) and
  // only runs while the slider is on screen.
  const clipRef = useRef(null);
  const lineRef = useRef(null);
  useEffect(() => {
    if (!autoPlay || !containerRef.current) return;
    let frame = null;
    const start = performance.now();
    const tick = (now) => {
      const pos = 50 + Math.sin((now - start) / 800) * 45;
      if (clipRef.current) clipRef.current.style.width = `${pos}%`;
      if (lineRef.current) lineRef.current.style.left = `${pos}%`;
      frame = requestAnimationFrame(tick);
    };
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && frame === null) frame = requestAnimationFrame(tick);
      if (!entry.isIntersecting && frame !== null) { cancelAnimationFrame(frame); frame = null; }
    });
    io.observe(containerRef.current);
    return () => { io.disconnect(); if (frame !== null) cancelAnimationFrame(frame); };
  }, [autoPlay]);

  const handlePointerDown = (e) => {
    if (autoPlay) return;
    setIsDragging(true);
    updatePosition(e.clientX);
  };

  const handlePointerMove = (e) => {
    if (isDragging) {
      updatePosition(e.clientX);
    }
  };

  const handlePointerUp = () => {
    setIsDragging(false);
  };

  useEffect(() => {
    if (isDragging) {
      window.addEventListener('pointermove', handlePointerMove);
      window.addEventListener('pointerup', handlePointerUp);
    } else {
      window.removeEventListener('pointermove', handlePointerMove);
      window.removeEventListener('pointerup', handlePointerUp);
    }
    return () => {
      window.removeEventListener('pointermove', handlePointerMove);
      window.removeEventListener('pointerup', handlePointerUp);
    };
  }, [isDragging]);

  const updatePosition = (clientX) => {
    if (containerRef.current) {
      const rect = containerRef.current.getBoundingClientRect();
      const x = clientX - rect.left;
      const percent = Math.max(0, Math.min(100, (x / rect.width) * 100));
      setPosition(percent);
    }
  };

  const handleKeyDown = (e) => {
    if (autoPlay) return;
    if (e.key === 'ArrowLeft') {
      e.preventDefault();
      setPosition(prev => Math.max(0, prev - 5));
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      setPosition(prev => Math.min(100, prev + 5));
    }
  };

  return (
    <div 
      className={`relative rounded-2xl overflow-hidden select-none shadow-2xl border border-card-border group ${className} ${!autoPlay ? 'cursor-ew-resize' : ''}`}
      ref={containerRef}
      onPointerDown={!autoPlay ? handlePointerDown : undefined}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      onKeyDown={!autoPlay ? handleKeyDown : undefined}
      tabIndex={!autoPlay ? 0 : undefined}
      role={!autoPlay ? 'slider' : undefined}
      aria-label={!autoPlay ? 'Before and after image comparison slider' : undefined}
      aria-valuemin={!autoPlay ? 0 : undefined}
      aria-valuemax={!autoPlay ? 100 : undefined}
      aria-valuenow={!autoPlay ? Math.round(position) : undefined}
      aria-valuetext={!autoPlay ? `Before image ${Math.round(position)}% visible` : undefined}
      style={{ touchAction: 'none' }}
    >
      <img 
        src={afterImage || image} 
        alt={afterImage ? 'After enhancement' : 'Enhanced image'}
        className={`w-full block pointer-events-none ${imageClass}`}
        loading={eager ? 'eager' : 'lazy'}
        decoding="async"
        onLoad={handleAfterLoad}
      />
      
      <div className="absolute top-4 right-4 bg-accent/90 text-white text-xs font-bold px-3 py-1.5 rounded-full z-0 pointer-events-none shadow-lg">
        After
      </div>

      <div 
        ref={clipRef}
        className="absolute top-0 left-0 h-full overflow-hidden z-10"
        style={{ width: `${position}%` }}
      >
        <img 
          src={beforeImage || image} 
          alt={beforeImage ? 'Before enhancement' : 'Original image'}
          className={`absolute top-0 left-0 h-full max-w-none pointer-events-none ${beforeImage ? '' : filterClass} ${imageClass}`}
          style={{ width: containerWidth ? `${containerWidth}px` : '100vw' }}
          loading={eager ? 'eager' : 'lazy'}
          decoding="async"
          onLoad={handleBeforeLoad}
        />
        <div className="absolute inset-0 bg-black/10 mix-blend-overlay pointer-events-none" />
        
        <div className="absolute top-4 left-4 bg-black/60 text-white text-xs font-bold px-3 py-1.5 rounded-full pointer-events-none shadow-lg whitespace-nowrap">
          Before
        </div>
      </div>

      {/* Slider Line & Handle */}
      <div 
        ref={lineRef}
        className="absolute top-0 bottom-0 w-[2px] bg-white shadow-[0_0_10px_rgba(255,255,255,0.5)] z-20 pointer-events-none flex items-center justify-center"
        style={{ left: `${position}%`, transform: 'translateX(-50%)' }}
      >
        {!autoPlay && (
          <div className="w-10 h-10 rounded-full bg-white text-accent flex items-center justify-center shadow-[0_0_20px_rgba(0,0,0,0.5)] transform transition-transform group-hover:scale-110 pointer-events-none">
            <MoveHorizontal className="w-5 h-5" />
          </div>
        )}
      </div>

      {/* Resolution badge — only for real results */}
      {showResolution && imgDimensions.enhancedW > 0 && (
        <div className="absolute bottom-4 right-4 bg-accent/90 text-white text-xs font-bold px-3 py-1.5 rounded-full z-20 pointer-events-none shadow-lg border border-accent-light/10 flex items-center gap-1.5">
          <svg className="w-3.5 h-3.5 text-accent-foreground" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
            <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 3.75v4.5m0-4.5h4.5m-4.5 0L9 9M3.75 20.25v-4.5m0 4.5h4.5m-4.5 0L9 15M20.25 3.75v4.5m0-4.5h-4.5m4.5 0L15 9m5.25 11.25v-4.5m0 4.5h-4.5m4.5 0L15 15" />
          </svg>
          <span>{imgDimensions.enhancedW} x {imgDimensions.enhancedH}</span>
        </div>
      )}
    </div>
  );
}
