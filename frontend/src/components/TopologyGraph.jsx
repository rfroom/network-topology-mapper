import React, { useState, useEffect, useRef } from 'react';
import * as d3 from 'd3';

const TopologyGraph = ({ nodes, links, onNodeClick, selectedNode }) => {
  const svgRef = useRef(null);
  const [dimensions, setDimensions] = useState({ width: 0, height: 0 });
  const containerRef = useRef(null);

  // Color scale for node groups
  const colorScale = d3.scaleOrdinal()
    .domain([1, 2])
    .range(['#4CAF50', '#FF9800']);

  // Handle window resize
  useEffect(() => {
    const handleResize = () => {
      if (containerRef.current) {
        setDimensions({
          width: containerRef.current.clientWidth,
          height: containerRef.current.clientHeight
        });
      }
    };

    handleResize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Main D3 visualization effect
  useEffect(() => {
    if (!svgRef.current || dimensions.width === 0 || dimensions.height === 0 || !nodes.length) return;

    // Clear previous SVG content
    d3.select(svgRef.current).selectAll('*').remove();

    // Create SVG container with zoom
    const svg = d3.select(svgRef.current)
      .attr('width', dimensions.width)
      .attr('height', dimensions.height);

    const g = svg.append('g');

    svg.call(d3.zoom()
      .scaleExtent([0.1, 4])
      .on('zoom', (event) => {
        g.attr('transform', event.transform);
      }));

    // Create a copy of nodes and links for simulation
    const nodesCopy = nodes.map(d => ({...d}));
    const linksCopy = links.map(d => ({...d}));

    // Create force simulation
    const simulation = d3.forceSimulation(nodesCopy)
      .force('link', d3.forceLink(linksCopy).id(d => d.id).distance(150))
      .force('charge', d3.forceManyBody().strength(-400))
      .force('center', d3.forceCenter(dimensions.width / 2, dimensions.height / 2))
      .force('collide', d3.forceCollide().radius(50));

    // Add links
    const link = g.append('g')
      .attr('class', 'links')
      .selectAll('line')
      .data(linksCopy)
      .join('line')
      .attr('stroke', '#999')
      .attr('stroke-opacity', 0.6)
      .attr('stroke-width', 2);

    // Add link labels group
    const linkLabels = g.append('g')
      .attr('class', 'link-labels')
      .selectAll('text')
      .data(linksCopy)
      .join('text')
      .attr('font-size', '10px')
      .attr('fill', '#666')
      .attr('text-anchor', 'middle')
      .attr('opacity', 0);

    // Add nodes group
    const node = g.append('g')
      .attr('class', 'nodes')
      .selectAll('g')
      .data(nodesCopy)
      .join('g')
      .call(drag(simulation));

    // Add node circles
    node.append('circle')
      .attr('r', 25)
      .attr('fill', d => colorScale(d.group))
      .attr('stroke', d => d.id === selectedNode ? '#2196F3' : '#fff')
      .attr('stroke-width', d => d.id === selectedNode ? 4 : 2)
      .style('cursor', 'pointer');

    // Add device icon (router symbol)
    node.append('text')
      .attr('text-anchor', 'middle')
      .attr('dy', '0.35em')
      .attr('font-size', '14px')
      .attr('fill', 'white')
      .attr('pointer-events', 'none')
      .text(d => d.platform?.includes('NX-OS') ? '⬡' : '◉');

    // Add node labels
    node.append('text')
      .attr('dy', 45)
      .attr('text-anchor', 'middle')
      .attr('font-size', '12px')
      .attr('font-weight', 'bold')
      .attr('fill', '#333')
      .attr('pointer-events', 'none')
      .text(d => d.name);

    // Add IP labels
    node.append('text')
      .attr('dy', 60)
      .attr('text-anchor', 'middle')
      .attr('font-size', '10px')
      .attr('fill', '#666')
      .attr('pointer-events', 'none')
      .text(d => d.ip || '');

    // Node interactions
    node.on('mouseover', function(event, d) {
      d3.select(this).select('circle')
        .attr('stroke', '#2196F3')
        .attr('stroke-width', 3);

      // Show connected link labels
      linkLabels
        .filter(l => l.source.id === d.id || l.target.id === d.id)
        .attr('opacity', 1);
    })
    .on('mouseout', function(event, d) {
      d3.select(this).select('circle')
        .attr('stroke', d.id === selectedNode ? '#2196F3' : '#fff')
        .attr('stroke-width', d.id === selectedNode ? 4 : 2);

      linkLabels.attr('opacity', 0);
    })
    .on('click', (event, d) => {
      event.stopPropagation();
      onNodeClick(d);
    });

    // Link interactions
    link.on('mouseover', function(event, d) {
      d3.select(this)
        .attr('stroke', '#2196F3')
        .attr('stroke-width', 3);
    })
    .on('mouseout', function() {
      d3.select(this)
        .attr('stroke', '#999')
        .attr('stroke-width', 2);
    });

    // Add tooltips
    node.append('title')
      .text(d => `${d.name}\nIP: ${d.ip || 'N/A'}\nPlatform: ${d.platform || 'Unknown'}`);

    // Update simulation on each tick
    simulation.on('tick', () => {
      link
        .attr('x1', d => d.source.x)
        .attr('y1', d => d.source.y)
        .attr('x2', d => d.target.x)
        .attr('y2', d => d.target.y);

      linkLabels
        .attr('x', d => (d.source.x + d.target.x) / 2)
        .attr('y', d => (d.source.y + d.target.y) / 2)
        .text(d => `${d.source_port || ''} ↔ ${d.target_port || ''}`);

      node.attr('transform', d => `translate(${d.x},${d.y})`);
    });

    // Drag behavior
    function drag(simulation) {
      function dragstarted(event, d) {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
      }

      function dragged(event, d) {
        d.fx = event.x;
        d.fy = event.y;
      }

      function dragended(event, d) {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
      }

      return d3.drag()
        .on('start', dragstarted)
        .on('drag', dragged)
        .on('end', dragended);
    }

    return () => {
      simulation.stop();
    };
  }, [nodes, links, dimensions, selectedNode, onNodeClick, colorScale]);

  return (
    <div ref={containerRef} style={{ width: '100%', height: '100%', minHeight: '500px', background: '#f5f5f5', borderRadius: '8px' }}>
      <svg ref={svgRef} style={{ display: 'block' }} />
    </div>
  );
};

export default TopologyGraph;
